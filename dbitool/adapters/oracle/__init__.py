"""Oracle 适配器主模块 - 组合式设计"""
from typing import List, Tuple
from .base_adapter import OracleBaseAdapter
from .thick_mode import ThickModeManager
from .cdb_manager import CDBManager
from .ddl_extractor import DDLExtractor


class OracleAdapter(OracleBaseAdapter):
    """
    Oracle 数据库适配器（组合模式）
    
    整合所有 Oracle 功能模块，提供统一的接口
    支持传统模式、CDB 和 PDB，兼容 Oracle 11g+
    """
    
    def __init__(self):
        super().__init__()
        # 初始化功能模块（延迟初始化，在连接后才创建）
        self._cdb_manager = None
        self._ddl_extractor = None
    
    def connect(self, config: dict) -> None:
        """
        建立 Oracle 连接
        
        Args:
            config: 数据库配置字典
        """
        # 调用基类连接方法
        super().connect(config)
        
        # 连接成功后初始化功能模块
        self._cdb_manager = CDBManager(self)
        self._ddl_extractor = DDLExtractor(self)
    
    # ========== DDL 提取功能（委托给 DDLExtractor） ==========
    
    def get_table_structure(self, table_name: str) -> Tuple[List[str], List[Tuple]]:
        """
        获取表结构
        
        Args:
            table_name: 表名，支持 schema.table 格式
        
        Returns:
            (列名列表, 数据行列表)
        """
        if not self._ddl_extractor:
            raise Exception("数据库未连接")
        return self._ddl_extractor.get_table_structure(table_name)
    
    def get_table_ddl(self, table_name: str) -> str:
        """
        获取表 DDL
        
        Args:
            table_name: 表名，支持 schema.table 格式
        
        Returns:
            DDL 语句字符串
        """
        if not self._ddl_extractor:
            raise Exception("数据库未连接")
        return self._ddl_extractor.get_table_ddl(table_name)
    
    def get_view_ddl(self, view_name: str) -> str:
        """
        获取视图 DDL
        
        Args:
            view_name: 视图名，支持 schema.view 格式
        
        Returns:
            DDL 语句字符串
        """
        if not self._ddl_extractor:
            raise Exception("数据库未连接")
        return self._ddl_extractor.get_view_ddl(view_name)
    
    def find_tables(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """
        模糊查找表（全局）
        
        Args:
            pattern: 搜索模式
        
        Returns:
            (列名列表, 数据行列表)
        """
        if not self._ddl_extractor:
            raise Exception("数据库未连接")
        return self._ddl_extractor.find_tables(pattern)
    
    def find_objects(self, pattern: str) -> Tuple[List[str], List[Tuple]]:
        """
        模糊查找对象（全局）
        
        Args:
            pattern: 搜索模式
        
        Returns:
            (列名列表, 数据行列表)
        """
        if not self._ddl_extractor:
            raise Exception("数据库未连接")
        return self._ddl_extractor.find_objects(pattern)
    
    # ========== CDB/PDB 管理功能（委托给 CDBManager） ==========
    
    def get_current_container(self) -> str:
        """
        获取当前容器名
        
        Returns:
            容器名称
        """
        if not self._cdb_manager:
            return "UNKNOWN"
        return self._cdb_manager.get_current_container()
    
    def is_cdb(self) -> bool:
        """
        检测是否为 CDB 架构
        
        Returns:
            是否为 CDB
        """
        if not self._cdb_manager:
            return False
        return self._cdb_manager.is_cdb()
    
    def list_pdbs(self) -> Tuple[List[str], List[Tuple]]:
        """
        列出所有 PDB
        
        Returns:
            (列名列表, 数据行列表)
        """
        if not self._cdb_manager:
            raise Exception("数据库未连接")
        return self._cdb_manager.list_pdbs()
    
    def switch_container(self, container_name: str) -> bool:
        """
        切换容器
        
        Args:
            container_name: 目标容器名称
        
        Returns:
            是否切换成功
        """
        if not self._cdb_manager:
            raise Exception("数据库未连接")
        return self._cdb_manager.switch_container(container_name)
    
    def go_back_to_root(self) -> bool:
        """
        切换回 CDB$ROOT（使用原始配置连接）
        
        Returns:
            是否切换成功
        """
        if not self._cdb_manager:
            raise Exception("数据库未连接")
        return self._cdb_manager.go_back_to_root()
    
    # ========== 静态方法（委托给 ThickModeManager） ==========
    
    @staticmethod
    def check_and_init_global_thick_mode(databases: List[dict]) -> None:
        """
        检查所有数据库配置，如果发现有需要 Thick 模式的配置，
        则尝试全局初始化 Oracle Client
        
        Args:
            databases: 数据库配置列表
        """
        ThickModeManager.check_and_init_global_thick_mode(databases)


# 导出主类
__all__ = ['OracleAdapter']
