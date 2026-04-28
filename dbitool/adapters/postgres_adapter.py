"""PostgreSQL数据库适配器"""
import psycopg2
from typing import List, Tuple
from .base import DatabaseAdapter, CursorWrapper


class PostgresAdapter(DatabaseAdapter):
    """PostgreSQL数据库适配器"""
    
    def __init__(self):
        self.connection = None
        self.cursor = None
        self.config = None
        self._db_type = "postgresql"
        self._autocommit_dml = False
        self._has_uncommitted_dml = False
    
    @property
    def db_type(self) -> str:
        return self._db_type
    
    def connect(self, config: dict) -> None:
        """建立PostgreSQL连接"""
        self.config = config
        
        # 构建连接参数
        conn_params = {
            'host': config['host'],
            'port': config['port'],
            'database': config['database'],
            'user': config['username'],
            'password': config['password']
        }
        
        # 添加可选参数
        if 'sslmode' in config:
            conn_params['sslmode'] = config['sslmode']
        
        # 设置连接超时时间，默认15秒
        conn_params['connect_timeout'] = config.get('connect_timeout', 15)
        
        self.connection = psycopg2.connect(**conn_params)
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
            self.cursor.close()
            self.cursor = None
        if self.connection:
            self.connection.close()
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
            # 返回包装后的游标，确保读取结束后关闭
            return columns, CursorWrapper(cursor)
        
        # 检查语句类型
        sql_upper = sql.strip().upper()
        ddl_keywords = ['CREATE', 'ALTER', 'DROP', 'TRUNCATE', 'GRANT', 'REVOKE']
        dml_keywords = ['INSERT', 'UPDATE', 'DELETE']
        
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
        # 解析表名，支持 schema.table 格式
        if '.' in table_name:
            parts = table_name.split('.', 1)
            schema = parts[0].strip().lower()
            table = parts[1].strip().lower()
        else:
            schema = None
            table = table_name.strip().lower()
        
        # 如果指定了schema，直接查询指定schema
        if schema:
            sql = """
                SELECT column_name, 
                       data_type,
                       CASE 
                           WHEN character_maximum_length IS NOT NULL 
                           THEN data_type || '(' || character_maximum_length || ')'
                           WHEN numeric_precision IS NOT NULL AND numeric_scale IS NOT NULL
                           THEN data_type || '(' || numeric_precision || ',' || numeric_scale || ')'
                           WHEN numeric_precision IS NOT NULL
                           THEN data_type || '(' || numeric_precision || ')'
                           ELSE data_type
                       END AS full_type,
                       CASE WHEN is_nullable = 'YES' THEN 'NULL' ELSE 'NOT NULL' END AS nullable,
                       column_default
                FROM information_schema.columns 
                WHERE table_schema = %s AND table_name = %s
                ORDER BY ordinal_position
            """
            columns, rows = self.execute(sql, (schema, table))
        else:
            # 首先尝试从当前schema查询
            sql = """
                SELECT column_name, 
                       data_type,
                       CASE 
                           WHEN character_maximum_length IS NOT NULL 
                           THEN data_type || '(' || character_maximum_length || ')'
                           WHEN numeric_precision IS NOT NULL AND numeric_scale IS NOT NULL
                           THEN data_type || '(' || numeric_precision || ',' || numeric_scale || ')'
                           WHEN numeric_precision IS NOT NULL
                           THEN data_type || '(' || numeric_precision || ')'
                           ELSE data_type
                       END AS full_type,
                       CASE WHEN is_nullable = 'YES' THEN 'NULL' ELSE 'NOT NULL' END AS nullable,
                       column_default
                FROM information_schema.columns 
                WHERE table_name = %s
                AND table_schema = current_schema()
                ORDER BY ordinal_position
            """
            columns, rows = self.execute(sql, (table,))
            
            # 如果没有找到结果，尝试查询所有可访问的schema
            if not rows:
                sql_all = """
                    SELECT column_name, 
                           data_type,
                           CASE 
                               WHEN character_maximum_length IS NOT NULL 
                               THEN data_type || '(' || character_maximum_length || ')'
                               WHEN numeric_precision IS NOT NULL AND numeric_scale IS NOT NULL
                               THEN data_type || '(' || numeric_precision || ',' || numeric_scale || ')'
                               WHEN numeric_precision IS NOT NULL
                               THEN data_type || '(' || numeric_precision || ')'
                               ELSE data_type
                           END AS full_type,
                           CASE WHEN is_nullable = 'YES' THEN 'NULL' ELSE 'NOT NULL' END AS nullable,
                           column_default
                    FROM information_schema.columns 
                    WHERE table_name = %s
                    ORDER BY ordinal_position
                """
                columns, rows = self.execute(sql_all, (table,))
        
        return columns, rows
    
    def get_table_ddl(self, table_name: str) -> str:
        """获取表DDL"""
        try:
            # 解析表名，支持 schema.table 格式
            if '.' in table_name:
                parts = table_name.split('.', 1)
                schema = parts[0].strip().lower()
                table = parts[1].strip().lower()
                schema_condition = "table_schema = %s"
                schema_param = schema
                
                # 检查表是否存在
                check_sql = "SELECT count(1) FROM information_schema.tables WHERE table_schema = %s AND table_name = %s"
                self.cursor.execute(check_sql, (schema, table))
                if self.cursor.fetchone()[0] == 0:
                    return f"table {table} 在 {schema} 用户下不存在"
            else:
                table = table_name.strip().lower()
                schema_condition = "table_schema = current_schema()"
                schema_param = None
                
                # 获取当前schema
                self.cursor.execute("SELECT current_schema()")
                current_schema = self.cursor.fetchone()[0]
                
                # 检查表是否存在
                check_sql = "SELECT count(1) FROM information_schema.tables WHERE table_schema = current_schema() AND table_name = %s"
                self.cursor.execute(check_sql, (table,))
                if self.cursor.fetchone()[0] == 0:
                    return f"table {table} 在 {current_schema} 用户下不存在"
            
            # PostgreSQL没有直接的DDL获取函数，需要从系统表重建
            # 获取表的基本信息
            if schema_param:
                sql_columns = f"""
                    SELECT column_name, 
                           data_type,
                           character_maximum_length,
                           numeric_precision,
                           numeric_scale,
                           is_nullable,
                           column_default
                    FROM information_schema.columns 
                    WHERE table_name = %s AND {schema_condition}
                    ORDER BY ordinal_position
                """
                self.cursor.execute(sql_columns, (table, schema_param))
            else:
                sql_columns = f"""
                    SELECT column_name, 
                           data_type,
                           character_maximum_length,
                           numeric_precision,
                           numeric_scale,
                           is_nullable,
                           column_default
                    FROM information_schema.columns 
                    WHERE table_name = %s AND {schema_condition}
                    ORDER BY ordinal_position
                """
                self.cursor.execute(sql_columns, (table,))
            
            columns = self.cursor.fetchall()
            
            if not columns:
                return f"表 {table_name} 不存在或无权限访问"
            
            # 构建CREATE TABLE语句
            ddl = f"CREATE TABLE {table_name} (\n"
            col_defs = []
            
            for col in columns:
                col_name, data_type, char_len, num_prec, num_scale, nullable, default = col
                
                # 构建数据类型
                if char_len:
                    type_def = f"{data_type}({char_len})"
                elif num_prec and num_scale:
                    type_def = f"{data_type}({num_prec},{num_scale})"
                elif num_prec:
                    type_def = f"{data_type}({num_prec})"
                else:
                    type_def = data_type
                
                # 构建列定义
                col_def = f"  {col_name} {type_def}"
                
                if default:
                    col_def += f" DEFAULT {default}"
                
                if nullable == 'NO':
                    col_def += " NOT NULL"
                
                col_defs.append(col_def)
            
            ddl += ",\n".join(col_defs)
            
            # 获取主键信息
            if schema_param:
                sql_pk = f"""
                    SELECT kcu.column_name
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu 
                      ON tc.constraint_name = kcu.constraint_name
                    WHERE tc.table_name = %s
                    AND tc.constraint_type = 'PRIMARY KEY'
                    AND {schema_condition}
                    ORDER BY kcu.ordinal_position
                """
                self.cursor.execute(sql_pk, (table, schema_param))
            else:
                sql_pk = f"""
                    SELECT kcu.column_name
                    FROM information_schema.table_constraints tc
                    JOIN information_schema.key_column_usage kcu 
                      ON tc.constraint_name = kcu.constraint_name
                    WHERE tc.table_name = %s
                    AND tc.constraint_type = 'PRIMARY KEY'
                    AND {schema_condition}
                    ORDER BY kcu.ordinal_position
                """
                self.cursor.execute(sql_pk, (table,))
            
            pk_columns = [row[0] for row in self.cursor.fetchall()]
            
            if pk_columns:
                ddl += f",\n  PRIMARY KEY ({', '.join(pk_columns)})"
            
            ddl += "\n);"
            
            return ddl
            
        except Exception as e:
            return f"获取DDL失败: {e}"
    
    def get_view_ddl(self, view_name: str) -> str:
        """获取视图DDL"""
        try:
            # 解析视图名，支持 schema.view 格式
            # 解析视图名，支持 schema.view 格式
            if '.' in view_name:
                parts = view_name.split('.', 1)
                schema = parts[0].strip().lower()
                view = parts[1].strip().lower()
                
                # 检查视图是否存在
                check_sql = "SELECT count(1) FROM information_schema.views WHERE table_schema = %s AND table_name = %s"
                self.cursor.execute(check_sql, (schema, view))
                if self.cursor.fetchone()[0] == 0:
                    return f"view {view} 在 {schema} 用户下不存在"
                
                sql = """
                    SELECT 'CREATE VIEW ' || table_name || ' AS ' || view_definition
                    FROM information_schema.views
                    WHERE table_schema = %s AND table_name = %s
                """
                self.cursor.execute(sql, (schema, view))
            else:
                view = view_name.strip().lower()
                
                # 获取当前schema
                self.cursor.execute("SELECT current_schema()")
                current_schema = self.cursor.fetchone()[0]
                
                # 检查视图是否存在
                check_sql = "SELECT count(1) FROM information_schema.views WHERE table_schema = current_schema() AND table_name = %s"
                self.cursor.execute(check_sql, (view,))
                if self.cursor.fetchone()[0] == 0:
                    return f"view {view} 在 {current_schema} 用户下不存在"
                
                sql = """
                    SELECT 'CREATE VIEW ' || table_name || ' AS ' || view_definition
                    FROM information_schema.views
                    WHERE table_name = %s
                    AND table_schema = current_schema()
                """
                self.cursor.execute(sql, (view,))
            
            result = self.cursor.fetchone()
            
            if result:
                return result[0] + ";"
            
            return f"视图 {view_name} 不存在或无权限访问"
            
        except Exception as e:
            return f"获取DDL失败: {e}"
    
    def find_tables(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找表（全局）"""
        sql = """
            SELECT table_schema, table_name,
                   (SELECT COUNT(*) FROM information_schema.columns c 
                    WHERE c.table_name = t.table_name 
                    AND c.table_schema = t.table_schema) AS column_count,
                   table_type
            FROM information_schema.tables t
            WHERE table_type = 'BASE TABLE'
            AND table_name LIKE %s
            ORDER BY table_schema, table_name
        """
        return self.execute(sql, (f"%{pattern.lower()}%",))
    
    def find_objects(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找对象（全局）"""
        sql = """
            SELECT table_schema as schema_name, table_name AS object_name, 
                   table_type AS object_type,
                   'N/A' AS created
            FROM information_schema.tables
            WHERE table_name LIKE %s
            UNION ALL
            SELECT routine_schema, routine_name, 
                   routine_type,
                   'N/A'
            FROM information_schema.routines
            WHERE routine_name LIKE %s
            UNION ALL
            SELECT trigger_schema, trigger_name,
                   'TRIGGER',
                   'N/A'
            FROM information_schema.triggers
            WHERE trigger_name LIKE %s
            UNION ALL
            SELECT sequence_schema, sequence_name,
                   'SEQUENCE',
                   'N/A'
            FROM information_schema.sequences
            WHERE sequence_name LIKE %s
            UNION ALL
            SELECT schemaname, indexname,
                   'INDEX',
                   'N/A'
            FROM pg_indexes
            WHERE indexname LIKE %s
            ORDER BY object_type, schema_name, object_name
        """
        pattern_lower = f"%{pattern.lower()}%"
        return self.execute(sql, (pattern_lower, pattern_lower, pattern_lower, pattern_lower, pattern_lower))
