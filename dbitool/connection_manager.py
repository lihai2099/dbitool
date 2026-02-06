"""数据库连接管理模块"""
from typing import Optional, Dict
from .adapters import OracleAdapter, MySQLAdapter, PostgresAdapter, DatabaseAdapter
from .connection_pool import get_global_pool


class ConnectionManager:
    """数据库连接管理器（使用连接池）"""
    
    def __init__(self, use_pool: bool = True):
        """
        初始化连接管理器
        
        Args:
            use_pool: 是否使用连接池（默认 True）
        """
        self.adapter: Optional[DatabaseAdapter] = None
        self.current_config: Optional[Dict] = None
        self.use_pool = use_pool
        self._pool = get_global_pool() if use_pool else None
    
    def connect(self, config: Dict) -> None:
        """
        连接到数据库
        
        Args:
            config: 数据库配置字典
        """
        if self.use_pool and 'id' in config:
            # 使用连接池
            self.adapter = self._pool.get_connection(config['id'], config)
            self.current_config = config
        else:
            # 不使用连接池，直接创建连接
            # 断开现有连接
            if self.adapter:
                self.disconnect()
            
            # 根据数据库类型创建适配器
            db_type = config['type'].lower()
            
            if db_type == 'oracle':
                self.adapter = OracleAdapter()
            elif db_type == 'mysql':
                self.adapter = MySQLAdapter()
            elif db_type in ('postgres', 'postgresql'):
                self.adapter = PostgresAdapter()
            else:
                raise ValueError(f"不支持的数据库类型: {db_type}")
            
            # 连接数据库
            self.adapter.connect(config)
            self.current_config = config
    
    def disconnect(self) -> None:
        """
        断开数据库连接
        
        注意: 使用连接池时，连接不会真正关闭，只是释放回池中
        """
        if self.adapter:
            if self.use_pool and self.current_config and 'id' in self.current_config:
                # 使用连接池，只释放连接
                self._pool.release_connection(self.current_config['id'])
            else:
                # 不使用连接池，真正断开连接
                self.adapter.disconnect()
            
            self.adapter = None
            self.current_config = None
    
    def close_connection(self) -> None:
        """
        真正关闭连接（即使使用连接池）
        
        用于程序退出或需要强制关闭连接的场景
        """
        if self.adapter:
            if self.use_pool and self.current_config and 'id' in self.current_config:
                # 从连接池中移除并关闭
                self._pool.close_connection(self.current_config['id'])
            else:
                # 直接断开
                self.adapter.disconnect()
            
            self.adapter = None
            self.current_config = None
    
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self.adapter is not None and self.adapter.is_connected
    
    def get_db_type(self) -> str:
        """获取当前数据库类型"""
        if self.adapter:
            return self.adapter.db_type
        return ""
    
    def get_db_name(self) -> str:
        """获取当前数据库名称"""
        if self.current_config:
            return self.current_config.get('name', '')
        return ""
    
    def get_pool_status(self) -> Optional[Dict]:
        """
        获取连接池状态（仅在使用连接池时有效）
        
        Returns:
            Dict: 连接池状态信息，如果未使用连接池则返回 None
        """
        if self.use_pool and self._pool:
            return self._pool.get_pool_status()
        return None
