"""Oracle SQL 查询构建器模块"""
from typing import Tuple, Optional


class QueryBuilder:
    """
    Oracle SQL 查询构建器
    
    提供常用查询的构建方法，减少字符串拼接
    """
    
    @staticmethod
    def build_table_structure_query(owner: Optional[str] = None) -> Tuple[str, tuple]:
        """
        构建获取表结构的查询
        
        Args:
            owner: 表所有者（schema），None 表示当前用户
        
        Returns:
            (SQL语句, 参数元组)
        """
        base_select = """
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
        """
        
        if owner:
            sql = f"{base_select} FROM all_tab_columns WHERE owner = :1 AND table_name = :2 ORDER BY column_id"
            return sql, (owner,)
        else:
            sql = f"{base_select} FROM user_tab_columns WHERE table_name = :1 ORDER BY column_id"
            return sql, ()
    
    @staticmethod
    def build_table_exists_query(owner: Optional[str] = None) -> Tuple[str, tuple]:
        """
        构建检查表是否存在的查询
        
        Args:
            owner: 表所有者（schema），None 表示当前用户
        
        Returns:
            (SQL语句, 参数元组)
        """
        if owner:
            return "SELECT count(1) FROM all_tables WHERE owner = :1 AND table_name = :2", (owner,)
        else:
            return "SELECT count(1) FROM user_tables WHERE table_name = :1", ()
    
    @staticmethod
    def build_view_exists_query(owner: Optional[str] = None) -> Tuple[str, tuple]:
        """
        构建检查视图是否存在的查询
        
        Args:
            owner: 视图所有者（schema），None 表示当前用户
        
        Returns:
            (SQL语句, 参数元组)
        """
        if owner:
            return "SELECT count(1) FROM all_views WHERE owner = :1 AND view_name = :2", (owner,)
        else:
            return "SELECT count(1) FROM user_views WHERE view_name = :1", ()
    
    @staticmethod
    def build_find_tables_query() -> str:
        """
        构建模糊查找表的查询
        
        Returns:
            SQL语句
        """
        return """
            SELECT owner, table_name, num_rows, 
                   TO_CHAR(last_analyzed, 'YYYY-MM-DD HH24:MI:SS') as last_analyzed
            FROM all_tables 
            WHERE table_name LIKE UPPER(:1)
            ORDER BY owner, table_name
        """
    
    @staticmethod
    def build_find_objects_query() -> str:
        """
        构建模糊查找对象的查询
        
        Returns:
            SQL语句
        """
        return """
            SELECT owner, object_name, object_type, status, 
                   TO_CHAR(created, 'YYYY-MM-DD HH24:MI:SS') as created
            FROM all_objects 
            WHERE object_name LIKE UPPER(:1)
            ORDER BY owner, object_type, object_name
        """
    
    @staticmethod
    def parse_schema_object(name: str) -> Tuple[Optional[str], str]:
        """
        解析 schema.object 格式的名称
        
        Args:
            name: 对象名称，可能包含 schema
        
        Returns:
            (schema, object_name) 元组，schema 可能为 None
        """
        if '.' in name:
            parts = name.split('.', 1)
            return parts[0].strip().upper(), parts[1].strip().upper()
        else:
            return None, name.strip().upper()
