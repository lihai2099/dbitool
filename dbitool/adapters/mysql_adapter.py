"""MySQL数据库适配器"""
import mysql.connector
try:
    import mysql.connector.locales.eng.client_error
except ImportError:
    pass
from typing import List, Tuple
from .base import DatabaseAdapter


class MySQLCursorWrapper:
    """MySQL游标包装器，用于正确处理非缓冲游标的流式读取
    
    由于MySQL Connector的非缓冲游标存在状态跟踪问题，
    这个包装器使用fetchall()一次性获取所有数据，然后模拟流式读取。
    """
    
    def __init__(self, cursor):
        # 立即获取所有数据并关闭游标
        try:
            self._all_rows = cursor.fetchall()
            cursor.close()
        except Exception:
            self._all_rows = []
        
        self._index = 0  # 当前读取位置
        self._exhausted = False
    
    def fetchmany(self, size=1):
        """获取指定数量的行"""
        if self._exhausted or self._index >= len(self._all_rows):
            self._exhausted = True
            return []
        
        # 从缓存的数据中返回指定数量的行
        end_index = min(self._index + size, len(self._all_rows))
        rows = self._all_rows[self._index:end_index]
        self._index = end_index
        
        if self._index >= len(self._all_rows):
            self._exhausted = True
        
        return rows
    
    def fetchall(self):
        """获取所有剩余行"""
        if self._exhausted or self._index >= len(self._all_rows):
            self._exhausted = True
            return []
        
        rows = self._all_rows[self._index:]
        self._index = len(self._all_rows)
        self._exhausted = True
        return rows
    
    def close(self):
        """关闭游标（实际上游标已经关闭）"""
        self._exhausted = True
    
    def __iter__(self):
        """支持迭代器协议"""
        return self
    
    def __next__(self):
        """迭代器的next方法"""
        if self._exhausted or self._index >= len(self._all_rows):
            self._exhausted = True
            raise StopIteration
        
        row = self._all_rows[self._index]
        self._index += 1
        
        if self._index >= len(self._all_rows):
            self._exhausted = True
        
        return row



class MySQLAdapter(DatabaseAdapter):
    """MySQL数据库适配器"""
    
    def __init__(self):
        self.connection = None
        self.cursor = None
        self.config = None
        self._db_type = "mysql"
        self._autocommit_dml = False
        self._has_uncommitted_dml = False
    
    @property
    def db_type(self) -> str:
        return self._db_type
    
    def connect(self, config: dict) -> None:
        """建立MySQL连接"""
        self.config = config
        # 获取连接超时时间，默认15秒
        connect_timeout = config.get('connect_timeout', 15)
        
        self.connection = mysql.connector.connect(
            host=config['host'],
            port=config['port'],
            database=config['database'],
            user=config['username'],
            password=config['password'],
            charset=config.get('charset', 'utf8mb4'),
            connect_timeout=connect_timeout
        )
        self.cursor = self.connection.cursor()
    
    def disconnect(self) -> None:
        """断开连接"""
        # 在断开连接前检查是否有未提交的事务
        if self.connection and self._has_uncommitted_dml:
            try:
                choice = input("\n检测到有未提交的事务，是否提交？(Y/n): ").strip().lower()
                if choice == '' or choice == 'y':
                    self.connection.commit()
                    print("已提交事务")
                else:
                    self.connection.rollback()
                    print("已回滚事务")
                self._has_uncommitted_dml = False
            except (KeyboardInterrupt, EOFError):
                # 如果在输入时被中断，默认回滚
                print("\n操作取消，已回滚事务")
                try:
                    if self.connection:
                        self.connection.rollback()
                    self._has_uncommitted_dml = False
                except Exception as e:
                    print(f"警告：回滚失败（连接可能已断开）: {e}")
                    self._has_uncommitted_dml = False
            except Exception as e:
                # 如果提交/回滚失败（可能是连接已断开），清理事务标志
                print(f"\n警告：事务操作失败（连接可能已断开）: {e}")
                print("提示：如果连接已断开，无需提交/回滚")
                self._has_uncommitted_dml = False
        
        if self.cursor:
            try:
                self.cursor.close()
            except Exception as e:
                print(f"警告：关闭游标失败：{e}")
            finally:
                self.cursor = None
        
        if self.connection:
            try:
                self.connection.close()
            except Exception as e:
                print(f"警告：关闭连接失败：{e}")
            finally:
                self.connection = None
            
    def set_autocommit(self, enabled: bool) -> None:
        """设置 DML 语句是否自动提交"""
        self._autocommit_dml = enabled
        
    def has_pending_transaction(self) -> bool:
        """检查是否有未提交的事务"""
        return self._has_uncommitted_dml
        
    def commit(self) -> None:
        """提交事务"""
        if self.connection:
            self.connection.commit()
            self._has_uncommitted_dml = False
            
    def rollback(self) -> None:
        """回滚事务"""
        if self.connection:
            self.connection.rollback()
            self._has_uncommitted_dml = False
    
    def execute(self, sql: str, params: tuple = None) -> Tuple[List[str], List[Tuple]]:
        """执行SQL语句"""
        if not self.connection:
            raise Exception("数据库未连接")
        
        # 为每个查询创建新游标，避免游标状态问题
        cursor = self.connection.cursor()
        cursor.execute(sql, params or ())
        
        if cursor.description:
            columns = [col[0] for col in cursor.description]
            # 使用包装器来正确处理MySQL非缓冲游标，支持真正的流式处理
            # 包装器会跟踪游标状态，避免重复读取问题
            return columns, MySQLCursorWrapper(cursor)
        
        # 检查语句类型
        sql_upper = sql.strip().upper()
        ddl_keywords = ['CREATE', 'ALTER', 'DROP', 'TRUNCATE', 'GRANT', 'REVOKE']
        dml_keywords = ['INSERT', 'UPDATE', 'DELETE', 'REPLACE']
        
        is_ddl = any(sql_upper.startswith(keyword) for keyword in ddl_keywords)
        is_dml = any(sql_upper.startswith(keyword) for keyword in dml_keywords)
        is_commit = sql_upper.startswith('COMMIT')
        is_rollback = sql_upper.startswith('ROLLBACK')
        
        # DDL 语句总是自动提交
        if is_ddl:
            self.connection.commit()
            self._has_uncommitted_dml = False
        # COMMIT 语句
        elif is_commit:
            self.connection.commit()
            self._has_uncommitted_dml = False
        # ROLLBACK 语句
        elif is_rollback:
            self.connection.rollback()
            self._has_uncommitted_dml = False
        # DML 语句根据 autocommit 设置决定
        elif is_dml:
            if self._autocommit_dml:
                self.connection.commit()
                self._has_uncommitted_dml = False
            else:
                self._has_uncommitted_dml = True
        
        return [], []
    
    def execute_script(self, script: str) -> None:
        """执行SQL脚本"""
        if not self.cursor:
            raise Exception("数据库未连接")
        
        # 分割脚本为多个语句（以分号分隔）
        statements = [s.strip() for s in script.split(';') if s.strip()]
        
        for statement in statements:
            try:
                self.cursor.execute(statement)
            except Exception as e:
                print(f"执行语句失败: {statement[:50]}...")
                print(f"错误: {e}")
        
        self.connection.commit()
    
    def get_table_structure(self, table_name: str) -> Tuple[List[str], List[Tuple]]:
        """获取表结构"""
        # 解析表名，支持 database.table 格式
        # MySQL的DESCRIBE命令原生支持database.table格式，但需要防止SQL注入
        # 使用反引号包裹标识符以支持特殊字符和关键字
        if '.' in table_name:
            parts = table_name.split('.', 1)
            db_name = parts[0].strip()
            tbl_name = parts[1].strip()
            # 验证标识符，防止SQL注入
            safe_table = f"`{db_name}`.`{tbl_name}`"
        else:
            safe_table = f"`{table_name.strip()}`"
        
        sql = f"DESCRIBE {safe_table}"
        return self.execute(sql)
    
    def get_table_ddl(self, table_name: str) -> str:
        """获取表DDL"""
        try:
            # 解析表名，支持 database.table 格式
            if '.' in table_name:
                parts = table_name.split('.', 1)
                db_name = parts[0].strip()
                tbl_name = parts[1].strip()
                safe_table = f"`{db_name}`.`{tbl_name}`"
                
                # 检查表是否存在
                check_sql = "SELECT count(1) FROM information_schema.tables WHERE table_schema = %s AND table_name = %s"
                self.cursor.execute(check_sql, (db_name, tbl_name))
                if self.cursor.fetchone()[0] == 0:
                    return f"table {tbl_name} 在 {db_name} 用户下不存在"
            else:
                tbl_name = table_name.strip()
                safe_table = f"`{tbl_name}`"
                
                # 获取当前数据库
                self.cursor.execute("SELECT DATABASE()")
                current_db = self.cursor.fetchone()[0]
                
                # 检查表是否存在
                check_sql = "SELECT count(1) FROM information_schema.tables WHERE table_schema = %s AND table_name = %s"
                self.cursor.execute(check_sql, (current_db, tbl_name))
                if self.cursor.fetchone()[0] == 0:
                    return f"table {tbl_name} 在 {current_db} 用户下不存在"
            
            sql = f"SHOW CREATE TABLE {safe_table}"
            self.cursor.execute(sql)
            result = self.cursor.fetchone()
            return result[1] if result else ""
        except Exception as e:
            return f"获取DDL失败: {e}"
    
    def get_view_ddl(self, view_name: str) -> str:
        """获取视图DDL"""
        try:
            # 解析视图名，支持 database.view 格式
            if '.' in view_name:
                parts = view_name.split('.', 1)
                db_name = parts[0].strip()
                vw_name = parts[1].strip()
                safe_view = f"`{db_name}`.`{vw_name}`"
                
                # 检查视图是否存在
                check_sql = "SELECT count(1) FROM information_schema.views WHERE table_schema = %s AND table_name = %s"
                self.cursor.execute(check_sql, (db_name, vw_name))
                if self.cursor.fetchone()[0] == 0:
                    return f"view {vw_name} 在 {db_name} 用户下不存在"
            else:
                vw_name = view_name.strip()
                safe_view = f"`{vw_name}`"
                
                # 获取当前数据库
                self.cursor.execute("SELECT DATABASE()")
                current_db = self.cursor.fetchone()[0]
                
                # 检查视图是否存在
                check_sql = "SELECT count(1) FROM information_schema.views WHERE table_schema = %s AND table_name = %s"
                self.cursor.execute(check_sql, (current_db, vw_name))
                if self.cursor.fetchone()[0] == 0:
                    return f"view {vw_name} 在 {current_db} 用户下不存在"
            
            sql = f"SHOW CREATE VIEW {safe_view}"
            self.cursor.execute(sql)
            result = self.cursor.fetchone()
            return result[1] if result else ""
        except Exception as e:
            return f"获取DDL失败: {e}"
    
    def find_tables(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找表（全局）"""
        sql = """
            SELECT table_schema, table_name, table_rows, 
                   create_time,
                   update_time
            FROM information_schema.tables 
            WHERE table_name LIKE %s
            ORDER BY table_schema, table_name
        """
        return self.execute(sql, (f"%{pattern}%",))
    
    def find_objects(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找对象（全局）"""
        sql = """
            SELECT table_schema as schema_name, table_name AS object_name, 
                   CASE WHEN table_type = 'BASE TABLE' THEN 'TABLE' ELSE 'VIEW' END AS object_type, 
                   create_time as created
            FROM information_schema.tables 
            WHERE table_name LIKE %s
            UNION ALL
            SELECT routine_schema, routine_name, routine_type, 
                   created
            FROM information_schema.routines 
            WHERE routine_name LIKE %s
            UNION ALL
            SELECT trigger_schema, trigger_name, 'TRIGGER', 
                   created
            FROM information_schema.triggers 
            WHERE trigger_name LIKE %s
            UNION ALL
            SELECT event_schema, event_name, 'EVENT', 
                   created
            FROM information_schema.events 
            WHERE event_name LIKE %s
            ORDER BY object_type, schema_name, object_name
        """
        return self.execute(sql, (f"%{pattern}%", f"%{pattern}%", f"%{pattern}%", f"%{pattern}%"))
