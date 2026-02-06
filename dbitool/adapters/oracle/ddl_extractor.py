"""Oracle DDL 提取模块"""
from typing import TYPE_CHECKING
from .query_builder import QueryBuilder

if TYPE_CHECKING:
    from .base_adapter import OracleBaseAdapter


class DDLExtractor:
    """
    Oracle DDL 提取器
    
    负责提取表结构、表DDL、视图DDL等
    """
    
    def __init__(self, adapter: 'OracleBaseAdapter'):
        """
        初始化 DDL 提取器
        
        Args:
            adapter: Oracle 基础适配器实例
        """
        self.adapter = adapter
        self.query_builder = QueryBuilder()
    
    def get_table_structure(self, table_name: str):
        """
        获取表结构
        
        Args:
            table_name: 表名，支持 schema.table 格式
        
        Returns:
            (列名列表, 数据行列表)
        """
        owner, table = self.query_builder.parse_schema_object(table_name)
        
        if owner:
            # 指定了 schema，从 all_tab_columns 查询
            sql, base_params = self.query_builder.build_table_structure_query(owner)
            params = base_params + (table,)
            columns, cursor = self.adapter.execute(sql, params)
            rows = list(cursor) if cursor else []
        else:
            # 未指定 schema，先从 user_tab_columns 查询
            sql, _ = self.query_builder.build_table_structure_query(None)
            columns, cursor = self.adapter.execute(sql, (table,))
            rows = list(cursor) if cursor else []
            
            # 如果没有找到结果，尝试从 all_tab_columns 查询当前schema的表
            if not rows:
                # 获取当前schema（考虑ALTER SESSION SET CURRENT_SCHEMA的情况）
                schema_sql = "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual"
                _, schema_cursor = self.adapter.execute(schema_sql, ())
                schema_rows = list(schema_cursor) if schema_cursor else []
                
                if schema_rows and len(schema_rows) > 0:
                    current_schema = schema_rows[0][0]
                    
                    # 使用当前schema作为owner查询
                    sql_all = """
                        SELECT column_name, data_type, 
                               CASE 
                                   WHEN data_type IN ('VARCHAR2', 'CHAR', 'NVARCHAR2', 'NCHAR') 
                                   THEN data_type || '(' || data_length || ')'
                                   WHEN data_type = 'NUMBER' AND data_precision IS NOT NULL
                                   THEN data_type || '(' || data_precision || 
                                        CASE WHEN data_scale > 0 THEN ',' || data_scale ELSE '' END || ')'
                                   ELSE data_type
                               END AS full_type,
                               nullable, 
                               data_default
                        FROM all_tab_columns 
                        WHERE owner = :1 AND table_name = :2
                        ORDER BY column_id
                    """
                    columns, cursor = self.adapter.execute(sql_all, (current_schema, table))
                    rows = list(cursor) if cursor else []
                
                # 如果还是没找到，尝试查询所有可访问的表（包括系统表）
                if not rows:
                    sql_any = """
                        SELECT column_name, data_type, 
                               CASE 
                                   WHEN data_type IN ('VARCHAR2', 'CHAR', 'NVARCHAR2', 'NCHAR') 
                                   THEN data_type || '(' || data_length || ')'
                                   WHEN data_type = 'NUMBER' AND data_precision IS NOT NULL
                                   THEN data_type || '(' || data_precision || 
                                        CASE WHEN data_scale > 0 THEN ',' || data_scale ELSE '' END || ')'
                                   ELSE data_type
                               END AS full_type,
                               nullable, 
                               data_default,
                               owner
                        FROM all_tab_columns 
                        WHERE table_name = :1
                        ORDER BY owner, column_id
                    """
                    columns, cursor = self.adapter.execute(sql_any, (table,))
                    rows = list(cursor) if cursor else []
                    
                    # 如果找到多个owner的同名表，取第一个并提示
                    if rows:
                        first_owner = rows[0][-1] if len(rows[0]) > 4 else None
                        # 移除owner列（只用于调试）
                        rows = [row[:-1] for row in rows]
                        # 打印找到的schema信息
                        if first_owner:
                            print(f"(从 {first_owner} schema 查询)")
                    
                    # 如果还是没找到，可能是同义词，尝试解析同义词
                    if not rows:
                        synonym_sql = """
                            SELECT table_owner, table_name 
                            FROM all_synonyms 
                            WHERE synonym_name = :1
                            AND (owner = 'PUBLIC' OR owner = SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA'))
                            ORDER BY DECODE(owner, 'PUBLIC', 2, 1)
                        """
                        _, syn_cursor = self.adapter.execute(synonym_sql, (table,))
                        syn_rows = list(syn_cursor) if syn_cursor else []
                        
                        if syn_rows and len(syn_rows) > 0:
                            real_owner = syn_rows[0][0]
                            real_table = syn_rows[0][1]
                            print(f"('{table}' 是同义词，指向 {real_owner}.{real_table})")
                            
                            # 使用真实的owner和table查询
                            sql_real = """
                                SELECT column_name, data_type, 
                                       CASE 
                                           WHEN data_type IN ('VARCHAR2', 'CHAR', 'NVARCHAR2', 'NCHAR') 
                                           THEN data_type || '(' || data_length || ')'
                                           WHEN data_type = 'NUMBER' AND data_precision IS NOT NULL
                                           THEN data_type || '(' || data_precision || 
                                                CASE WHEN data_scale > 0 THEN ',' || data_scale ELSE '' END || ')'
                                           ELSE data_type
                                       END AS full_type,
                                       nullable, 
                                       data_default
                                FROM all_tab_columns 
                                WHERE owner = :1 AND table_name = :2
                                ORDER BY column_id
                            """
                            columns, cursor = self.adapter.execute(sql_real, (real_owner, real_table))
                            rows = list(cursor) if cursor else []
        
        return columns, rows
    
    def get_table_ddl(self, table_name: str) -> str:
        """
        获取表 DDL
        
        Args:
            table_name: 表名，支持 schema.table 格式
        
        Returns:
            DDL 语句字符串
        """
        try:
            owner, table = self.query_builder.parse_schema_object(table_name)
            
            if owner:
                # 检查表是否存在
                check_sql, base_params = self.query_builder.build_table_exists_query(owner)
                params = base_params + (table,)
                self.adapter.cursor.execute(check_sql, params)
                if self.adapter.cursor.fetchone()[0] == 0:
                    return f"table {table} 在 {owner} 用户下不存在"
                
                # 获取 DDL
                sql = "SELECT DBMS_METADATA.GET_DDL('TABLE', :1, :2) FROM DUAL"
                self.adapter.cursor.execute(sql, (table, owner))
            else:
                # 获取当前用户
                user_sql = "SELECT user FROM dual"
                self.adapter.cursor.execute(user_sql)
                current_user = self.adapter.cursor.fetchone()[0]
                
                # 检查表是否存在
                check_sql, _ = self.query_builder.build_table_exists_query(None)
                self.adapter.cursor.execute(check_sql, (table,))
                if self.adapter.cursor.fetchone()[0] == 0:
                    return f"table {table} 在 {current_user} 用户下不存在"
                
                # 获取 DDL
                sql = "SELECT DBMS_METADATA.GET_DDL('TABLE', UPPER(:1)) FROM DUAL"
                self.adapter.cursor.execute(sql, (table_name,))
            
            result = self.adapter.cursor.fetchone()
            if result and result[0]:
                # 处理 CLOB 类型
                ddl = result[0]
                if hasattr(ddl, 'read'):
                    return ddl.read()
                return str(ddl)
            return ""
        except Exception as e:
            # 捕获特定错误并优化显示
            error_msg = str(e)
            if "ORA-31603" in error_msg:
                return f"获取DDL失败: 对象不存在或无权限访问 ({error_msg.split(':')[0]})"
            return f"获取DDL失败: {e}"
    
    def get_view_ddl(self, view_name: str) -> str:
        """
        获取视图 DDL
        
        Args:
            view_name: 视图名，支持 schema.view 格式
        
        Returns:
            DDL 语句字符串
        """
        try:
            owner, view = self.query_builder.parse_schema_object(view_name)
            
            if owner:
                # 检查视图是否存在
                check_sql, base_params = self.query_builder.build_view_exists_query(owner)
                params = base_params + (view,)
                self.adapter.cursor.execute(check_sql, params)
                if self.adapter.cursor.fetchone()[0] == 0:
                    return f"view {view} 在 {owner} 用户下不存在"
                
                # 获取 DDL
                sql = "SELECT DBMS_METADATA.GET_DDL('VIEW', :1, :2) FROM DUAL"
                self.adapter.cursor.execute(sql, (view, owner))
            else:
                # 获取当前用户
                user_sql = "SELECT user FROM dual"
                self.adapter.cursor.execute(user_sql)
                current_user = self.adapter.cursor.fetchone()[0]
                
                # 检查视图是否存在
                check_sql, _ = self.query_builder.build_view_exists_query(None)
                self.adapter.cursor.execute(check_sql, (view,))
                if self.adapter.cursor.fetchone()[0] == 0:
                    return f"view {view} 在 {current_user} 用户下不存在"
                
                # 获取 DDL
                sql = "SELECT DBMS_METADATA.GET_DDL('VIEW', UPPER(:1)) FROM DUAL"
                self.adapter.cursor.execute(sql, (view_name,))
            
            result = self.adapter.cursor.fetchone()
            if result and result[0]:
                # 处理 CLOB 类型
                ddl = result[0]
                if hasattr(ddl, 'read'):
                    return ddl.read()
                return str(ddl)
            return ""
        except Exception as e:
            # 捕获特定错误并优化显示
            error_msg = str(e)
            if "ORA-31603" in error_msg:
                return f"获取DDL失败: 对象不存在或无权限访问 ({error_msg.split(':')[0]})"
            return f"获取DDL失败: {e}"
    
    def find_tables(self, pattern: str):
        """
        模糊查找表（全局）
        
        Args:
            pattern: 搜索模式
        
        Returns:
            (列名列表, 数据行列表)
        """
        sql = self.query_builder.build_find_tables_query()
        return self.adapter.execute(sql, (f"%{pattern}%",))
    
    def find_objects(self, pattern: str):
        """
        模糊查找对象（全局）
        
        Args:
            pattern: 搜索模式
        
        Returns:
            (列名列表, 数据行列表)
        """
        sql = self.query_builder.build_find_objects_query()
        return self.adapter.execute(sql, (f"%{pattern}%",))
