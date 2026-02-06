"""数据库适配器抽象基类"""
from abc import ABC, abstractmethod
from typing import List, Tuple, Any, Optional


class DatabaseAdapter(ABC):
    """数据库适配器抽象基类"""
    
    @abstractmethod
    def connect(self, config: dict) -> None:
        """建立数据库连接"""
        pass
    
    @abstractmethod
    def disconnect(self) -> None:
        """断开数据库连接"""
        pass
    
    @abstractmethod
    def execute(self, sql: str, params: tuple = None) -> Tuple[List[str], List[Tuple]]:
        """执行SQL，返回(列名列表, 数据行列表)"""
        pass
    
    @abstractmethod
    def execute_script(self, script: str) -> None:
        """执行SQL脚本"""
        pass
    
    @abstractmethod
    def get_table_structure(self, table_name: str) -> Tuple[List[str], List[Tuple]]:
        """获取表结构 (desc命令)"""
        pass
    
    @abstractmethod
    def get_table_ddl(self, table_name: str) -> str:
        """获取表的DDL语句 (gettabsql命令)"""
        pass
    
    @abstractmethod
    def get_view_ddl(self, view_name: str) -> str:
        """获取视图的DDL语句 (getviewsql命令)"""
        pass
    
    @abstractmethod
    def find_tables(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找表 (findtab命令)"""
        pass
    
    @abstractmethod
    def find_objects(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """模糊查找对象 (findobj命令)"""
        pass
    
    @abstractmethod
    def set_autocommit(self, enabled: bool) -> None:
        """设置 DML 语句是否自动提交"""
        pass
    
    @abstractmethod
    def has_pending_transaction(self) -> bool:
        """检查是否有未提交的事务"""
        pass
    
    @abstractmethod
    def commit(self) -> None:
        """提交事务"""
        pass
    
    @abstractmethod
    def rollback(self) -> None:
        """回滚事务"""
        pass
    
    @property
    @abstractmethod
    def db_type(self) -> str:
        """返回数据库类型"""
        pass
    
    @property
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return hasattr(self, 'connection') and self.connection is not None


class CursorWrapper:
    """游标包装器：在读完后自动关闭游标"""

    def __init__(self, cursor):
        self._cursor = cursor
        self._closed = False

    def close(self) -> None:
        if self._closed:
            return
        try:
            self._cursor.close()
        except Exception:
            pass
        self._closed = True

    def fetchmany(self, size: int = 1):
        if self._closed:
            return []
        rows = self._cursor.fetchmany(size)
        if not rows:
            self.close()
        return rows

    def fetchall(self):
        if self._closed:
            return []
        rows = self._cursor.fetchall()
        self.close()
        return rows

    def __iter__(self):
        return self

    def __next__(self):
        if self._closed:
            raise StopIteration
        row = self._cursor.fetchone()
        if row is None:
            self.close()
            raise StopIteration
        return row
