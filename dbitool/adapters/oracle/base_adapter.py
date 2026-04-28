"""Oracle 基础适配器模块"""
import oracledb
import cryptography  # 显式导入，防止PyInstaller打包时遗漏
from typing import List, Tuple, Optional
from ..base import DatabaseAdapter, CursorWrapper
from .thick_mode import ThickModeManager


class OracleBaseAdapter(DatabaseAdapter):
    """
    Oracle 数据库基础适配器
    
    负责基础连接、SQL执行和事务管理
    """
    
    def __init__(self):
        self.connection = None
        self.cursor = None
        self.config = None
        self._db_type = "oracle"
        self._current_container = None
        self._use_thick_mode = False  # 跟踪当前使用的模式
        self._autocommit_dml = False  # DML 语句是否自动提交
        self._has_uncommitted_dml = False  # 是否有未提交的 DML 语句
        self.thick_mode_manager = ThickModeManager()
    
    @property
    def db_type(self) -> str:
        return self._db_type
    
    def connect(self, config: dict) -> None:
        """
        建立 Oracle 连接，支持传统模式、CDB 和 PDB
        自动支持 Oracle 11g（通过 Thick 模式）和 12c+（通过 Thin 模式）
        
        Args:
            config: 数据库配置字典
        """
        self.config = config
        
        # 检查是否强制使用 Thick 模式
        force_thick = config.get('force_thick_mode', False)
        oracle_client_lib_dir = config.get('oracle_client_lib_dir')
        
        # 构建 DSN
        dsn = oracledb.makedsn(
            host=config['host'],
            port=config['port'],
            service_name=config['service_name']
        )
        
        # 处理特权连接模式
        mode = oracledb.AUTH_MODE_DEFAULT
        if config.get('sys_mode') == 'sysdba':
            mode = oracledb.AUTH_MODE_SYSDBA
        elif config.get('sys_mode') == 'sysoper':
            mode = oracledb.AUTH_MODE_SYSOPER
        
        connection_error = None
        
        # 如果强制使用 Thick 模式，先初始化
        if force_thick:
            if not self.thick_mode_manager.init_thick_mode(oracle_client_lib_dir):
                raise Exception(
                    "无法初始化 Thick 模式。请确保已安装 Oracle Client 库。\n"
                    "下载地址: https://www.oracle.com/database/technologies/instant-client/downloads.html"
                )
            self._use_thick_mode = True
        
        # 尝试连接
        try:
            # 获取连接超时时间，默认15秒
            connect_timeout = config.get('connect_timeout', 15)
            
            self.connection = oracledb.connect(
                user=config['username'],
                password=config['password'],
                dsn=dsn,
                mode=mode,
                tcp_connect_timeout=connect_timeout
            )
            self.cursor = self.connection.cursor()
            
        except Exception as e:
            connection_error = e
            
            # 如果不是强制 Thick 模式，且错误可能是版本不兼容，尝试降级到 Thick 模式
            if not force_thick and not self._use_thick_mode and \
               self.thick_mode_manager.is_version_incompatible_error(e):
                print(f"⚠ Thin 模式连接失败，尝试降级到 Thick 模式...")
                
                # 尝试初始化 Thick 模式
                if self.thick_mode_manager.init_thick_mode(oracle_client_lib_dir):
                    try:
                        # 重新尝试连接
                        self.connection = oracledb.connect(
                            user=config['username'],
                            password=config['password'],
                            dsn=dsn,
                            mode=mode,
                            tcp_connect_timeout=connect_timeout
                        )
                        self.cursor = self.connection.cursor()
                        self._use_thick_mode = True
                        print(f"✓ 已切换到 Thick 模式")
                        connection_error = None  # 清除错误
                    except Exception as thick_error:
                        connection_error = thick_error
                else:
                    # Thick 模式初始化失败
                    raise Exception(
                        f"Thin 模式连接失败（可能是 Oracle 11g 数据库）。\n"
                        f"尝试使用 Thick 模式，但需要 Oracle Client 库。\n\n"
                        f"请安装 Oracle Instant Client:\n"
                        f"  1. 下载: https://www.oracle.com/database/technologies/instant-client/downloads.html\n"
                        f"  2. 配置环境变量（PATH）或在配置文件中指定路径\n"
                        f"  3. 重新连接\n\n"
                        f"原始错误: {str(e)}"
                    )
            
            # 如果仍有错误，抛出
            if connection_error:
                raise connection_error
        
        # 初始化当前容器名
        try:
            sql = "SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
            self.cursor.execute(sql)
            result = self.cursor.fetchone()
            self._current_container = result[0] if result else None
        except:
            self._current_container = None
    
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
    
    def execute(self, sql: str, params: tuple = None) -> Tuple[List[str], any]:
        """
        执行 SQL 语句
        
        Args:
            sql: SQL 语句
            params: 参数元组
        
        Returns:
            (列名列表, 数据行列表或游标)
        """
        if not self.connection:
            raise Exception("数据库未连接")
        
        # 为每个查询创建新游标，避免游标状态问题
        cursor = self.connection.cursor()
        # 当 params 为 None 或空时，不传参数——避免 oracledb thin 模式下
        # cursor.execute(sql, ()) 与 cursor.execute(sql) 行为不同的问题
        # 特别是 CTE (WITH...SELECT) 查询在传入空元组时可能导致 cursor.description 为 None
        if params:
            cursor.execute(sql, params)
        else:
            cursor.execute(sql)
        
        if cursor.description:
            columns = [col[0] for col in cursor.description]
            # 返回包装后的游标，确保读取结束后关闭
            return columns, CursorWrapper(cursor)
        
        # cursor.description 为 None：可能是 oracledb 的延迟填充行为
        # 对于 CTE (WITH) 或 SELECT 开头的查询，尝试主动 fetch 一行来触发描述符填充
        sql_stripped = sql.strip().upper()
        is_query = sql_stripped.startswith('SELECT') or sql_stripped.startswith('WITH')
        if is_query:
            try:
                first_row = cursor.fetchone()
                if cursor.description:
                    columns = [col[0] for col in cursor.description]
                    # 将已取出的第一行包装回去
                    return columns, CursorWrapper(cursor, prefetched_row=first_row)
                elif first_row is not None:
                    # description 仍为 None 但有数据，尽力返回
                    return [], []
            except Exception:
                pass
        
        # 检查语句类型
        sql_upper = sql.strip().upper()
        ddl_keywords = ['CREATE', 'ALTER', 'DROP', 'TRUNCATE', 'GRANT', 'REVOKE']
        dml_keywords = ['INSERT', 'UPDATE', 'DELETE', 'MERGE']
        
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
        """
        执行 SQL 脚本
        
        Args:
            script: SQL 脚本内容
        """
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
    
    # 以下方法将由子类或组合类实现
    def get_table_structure(self, table_name: str) -> Tuple[List[str], List[Tuple]]:
        """获取表结构（由 DDLExtractor 实现）"""
        raise NotImplementedError("This method should be implemented by DDLExtractor")
    
    def get_table_ddl(self, table_name: str) -> str:
        """获取表 DDL（由 DDLExtractor 实现）"""
        raise NotImplementedError("This method should be implemented by DDLExtractor")
    
    def get_view_ddl(self, view_name: str) -> str:
        """获取视图 DDL（由 DDLExtractor 实现）"""
        raise NotImplementedError("This method should be implemented by DDLExtractor")
    
    def find_tables(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找表（由 DDLExtractor 实现）"""
        raise NotImplementedError("This method should be implemented by DDLExtractor")
    
    def find_objects(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找对象（由 DDLExtractor 实现）"""
        raise NotImplementedError("This method should be implemented by DDLExtractor")
