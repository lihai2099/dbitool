"""数据库连接池模块"""
from typing import Dict, Optional, Tuple
from datetime import datetime, timedelta
from .adapters import DatabaseAdapter, OracleAdapter, MySQLAdapter, PostgresAdapter


class ConnectionPool:
    """
    数据库连接池
    
    管理多个数据库连接，支持连接复用和自动清理
    """
    
    def __init__(self, max_idle_time: int = 300):
        """
        初始化连接池
        
        Args:
            max_idle_time: 最大空闲时间（秒），默认 5 分钟
        """
        # 连接池: {db_id: (adapter, config, last_used_time)}
        self._pool: Dict[int, Tuple[DatabaseAdapter, Dict, datetime]] = {}
        self._max_idle_time = timedelta(seconds=max_idle_time)
        self._current_db_id: Optional[int] = None
    
    def get_connection(self, db_id: int, config: Dict) -> DatabaseAdapter:
        """
        获取数据库连接（复用或新建）
        
        Args:
            db_id: 数据库 ID
            config: 数据库配置
        
        Returns:
            DatabaseAdapter: 数据库适配器实例
        """
        # 清理过期的空闲连接（不包括当前连接）
        self._cleanup_idle_connections(exclude_id=db_id)
        
        # 检查是否有可用连接
        if db_id in self._pool:
            adapter, cached_config, last_used = self._pool[db_id]
            
            # 检查连接是否过期
            if datetime.now() - last_used < self._max_idle_time:
                # 检查连接是否仍然有效
                if adapter.is_connected:
                    # 检查配置是否变化（密码可能被更新）
                    if self._is_config_same(cached_config, config):
                        # 连接有效且配置未变，复用连接
                        self._pool[db_id] = (adapter, config, datetime.now())
                        self._current_db_id = db_id
                        return adapter
            
            # 连接过期或无效，关闭并移除
            try:
                adapter.disconnect()
            except Exception:
                pass  # 忽略断开连接时的错误
            del self._pool[db_id]
        
        # 创建新连接
        adapter = self._create_adapter(config)
        adapter.connect(config)
        
        # 添加到连接池
        self._pool[db_id] = (adapter, config, datetime.now())
        self._current_db_id = db_id
        
        return adapter
    
    def _create_adapter(self, config: Dict) -> DatabaseAdapter:
        """
        根据配置创建适配器
        
        Args:
            config: 数据库配置
        
        Returns:
            DatabaseAdapter: 数据库适配器实例
        """
        db_type = config['type'].lower()
        
        if db_type == 'oracle':
            return OracleAdapter()
        elif db_type == 'mysql':
            return MySQLAdapter()
        elif db_type in ('postgres', 'postgresql'):
            return PostgresAdapter()
        else:
            raise ValueError(f"不支持的数据库类型: {db_type}")
    
    def _is_config_same(self, config1: Dict, config2: Dict) -> bool:
        """
        比较两个配置是否相同（忽略密码字段，因为密码可能已解密）
        
        Args:
            config1: 配置1
            config2: 配置2
        
        Returns:
            bool: 是否相同
        """
        # 比较关键字段
        key_fields = ['type', 'host', 'port', 'username']
        
        for field in key_fields:
            if config1.get(field) != config2.get(field):
                return False
        
        # 根据数据库类型比较特定字段
        db_type = config1.get('type', '').lower()
        
        if db_type == 'oracle':
            if config1.get('service_name') != config2.get('service_name'):
                return False
            if config1.get('mode') != config2.get('mode'):
                return False
        elif db_type == 'mysql':
            if config1.get('database') != config2.get('database'):
                return False
        elif db_type in ('postgres', 'postgresql'):
            if config1.get('database') != config2.get('database'):
                return False
        
        return True
    
    def release_connection(self, db_id: int) -> None:
        """
        释放连接（不关闭，只更新最后使用时间）
        
        Args:
            db_id: 数据库 ID
        """
        if db_id in self._pool:
            adapter, config, _ = self._pool[db_id]
            self._pool[db_id] = (adapter, config, datetime.now())
    
    def _cleanup_idle_connections(self, exclude_id: Optional[int] = None) -> None:
        """
        清理空闲超时的连接
        
        Args:
            exclude_id: 要排除的数据库 ID（当前正在使用的连接）
        """
        now = datetime.now()
        to_remove = []
        
        for db_id, (adapter, config, last_used) in self._pool.items():
            # 跳过当前连接和排除的连接
            if db_id == self._current_db_id or db_id == exclude_id:
                continue
            
            # 检查是否超时
            if now - last_used > self._max_idle_time:
                to_remove.append(db_id)
        
        # 移除超时的连接
        for db_id in to_remove:
            adapter, _, _ = self._pool[db_id]
            try:
                adapter.disconnect()
            except Exception:
                pass  # 忽略断开连接时的错误
            del self._pool[db_id]
    
    def close_connection(self, db_id: int) -> None:
        """
        关闭并移除指定连接
        
        Args:
            db_id: 数据库 ID
        """
        if db_id in self._pool:
            adapter, _, _ = self._pool[db_id]
            try:
                adapter.disconnect()
            except Exception:
                pass  # 忽略断开连接时的错误
            del self._pool[db_id]
            
            if self._current_db_id == db_id:
                self._current_db_id = None
    
    def close_all(self) -> None:
        """关闭所有连接并清空连接池"""
        for db_id in list(self._pool.keys()):
            adapter, _, _ = self._pool[db_id]
            try:
                adapter.disconnect()
            except Exception:
                pass  # 忽略断开连接时的错误
        
        self._pool.clear()
        self._current_db_id = None
    
    def get_pool_status(self) -> Dict:
        """
        获取连接池状态信息
        
        Returns:
            Dict: 连接池状态
        """
        now = datetime.now()
        connections = []
        
        for db_id, (adapter, config, last_used) in self._pool.items():
            idle_time = (now - last_used).total_seconds()
            connections.append({
                'db_id': db_id,
                'db_name': config.get('name', 'Unknown'),
                'db_type': config.get('type', 'Unknown'),
                'is_connected': adapter.is_connected,
                'idle_seconds': int(idle_time),
                'is_current': db_id == self._current_db_id
            })
        
        return {
            'total_connections': len(self._pool),
            'current_db_id': self._current_db_id,
            'max_idle_time': int(self._max_idle_time.total_seconds()),
            'connections': connections
        }


# 全局连接池实例
_global_pool: Optional[ConnectionPool] = None


def get_global_pool() -> ConnectionPool:
    """
    获取全局连接池实例（单例模式）
    
    Returns:
        ConnectionPool: 全局连接池
    """
    global _global_pool
    if _global_pool is None:
        _global_pool = ConnectionPool()
    return _global_pool


def reset_global_pool() -> None:
    """重置全局连接池（用于测试）"""
    global _global_pool
    if _global_pool is not None:
        _global_pool.close_all()
        _global_pool = None
