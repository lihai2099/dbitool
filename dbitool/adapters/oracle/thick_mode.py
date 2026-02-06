"""Oracle Thick 模式管理模块"""
import oracledb
from typing import List, Optional


class ThickModeManager:
    """
    Oracle Thick 模式管理器
    
    负责 Oracle Client 库的初始化和版本兼容性检测
    """
    
    _thick_mode_initialized = False  # 全局标志，跟踪 Thick 模式是否已初始化
    
    @classmethod
    def init_thick_mode(cls, lib_dir: Optional[str] = None) -> bool:
        """
        初始化 Thick 模式（需要 Oracle Client 库）
        
        Args:
            lib_dir: Oracle Client 库目录路径（可选）
        
        Returns:
            bool: 初始化是否成功
        """
        if cls._thick_mode_initialized:
            return True
        
        try:
            oracledb.init_oracle_client(lib_dir=lib_dir)
            cls._thick_mode_initialized = True
            return True
        except Exception as e:
            error_msg = str(e)
            # 如果已经初始化过，忽略错误
            if 'already been initialized' in error_msg.lower():
                cls._thick_mode_initialized = True
                return True
            return False
    
    @classmethod
    def is_initialized(cls) -> bool:
        """检查 Thick 模式是否已初始化"""
        return cls._thick_mode_initialized
    
    @staticmethod
    def is_version_incompatible_error(error: Exception) -> bool:
        """
        检测是否为版本不兼容错误（通常是 Oracle 11g 与 Thin 模式不兼容）
        
        Args:
            error: 异常对象
        
        Returns:
            bool: 是否为版本不兼容错误
        """
        error_msg = str(error).lower()
        # 常见的版本不兼容错误标识
        incompatible_keywords = [
            'dpi-1047',      # Oracle Client 版本不兼容
            'dpi-1080',      # 连接字符串解析错误（可能是版本问题）
            'ora-28040',     # 不支持的客户端版本
            'protocol',      # 协议不兼容
            'not supported', # 不支持的特性
            'version',       # 版本相关错误
        ]
        return any(keyword in error_msg for keyword in incompatible_keywords)
    
    @staticmethod
    def check_and_init_global_thick_mode(databases: List[dict]) -> None:
        """
        检查所有数据库配置，如果发现有需要 Thick 模式的配置，
        则尝试全局初始化 Oracle Client。
        这是为了防止先使用了 Thin 模式连接后，无法再切换到 Thick 模式的问题。
        
        Args:
            databases: 数据库配置列表
        """
        # 检查是否有任何配置需要 Thick 模式
        needs_thick_mode = False
        lib_dir = None
        
        for db in databases:
            if db.get('type') == 'oracle':
                if db.get('force_thick_mode'):
                    needs_thick_mode = True
                    # 优先使用配置中的 lib_dir
                    if db.get('oracle_client_lib_dir'):
                        lib_dir = db.get('oracle_client_lib_dir')
                        break  # 找到一个明确指定路径的就使用它
        
        if needs_thick_mode:
            try:
                ThickModeManager.init_thick_mode(lib_dir)
            except Exception:
                # 忽略错误，后续连接时会再次尝试并报错
                pass
