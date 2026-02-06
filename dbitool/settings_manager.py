"""全局设置管理模块"""
import json
import os
from typing import Dict, Any


class SettingsManager:
    """全局设置管理器"""
    
    DEFAULT_SETTINGS = {
        "delimiter": "|"
    }
    
    def __init__(self, config_dir: str = None):
        """
        初始化设置管理器
        
        Args:
            config_dir: 配置文件目录，如果为None则使用默认目录
        """
        if config_dir is None:
            from .config_loader import ConfigLoader
            config_dir = ConfigLoader.get_config_dir()
        
        self.config_dir = config_dir
        self.settings_file = os.path.join(config_dir, 'settings.json')
        self.settings = self._load_settings()
    
    def _load_settings(self) -> Dict[str, Any]:
        """
        从文件加载设置
        
        Returns:
            设置字典
        """
        if not os.path.exists(self.settings_file):
            # 如果配置文件不存在，使用默认设置并创建文件
            self._save_settings(self.DEFAULT_SETTINGS)
            return self.DEFAULT_SETTINGS.copy()
        
        try:
            with open(self.settings_file, 'r', encoding='utf-8') as f:
                settings = json.load(f)
            
            # 合并默认设置，确保所有必需的键都存在
            merged_settings = self.DEFAULT_SETTINGS.copy()
            merged_settings.update(settings)
            
            return merged_settings
        except (json.JSONDecodeError, IOError) as e:
            print(f"警告: 加载设置文件失败: {e}")
            print("使用默认设置")
            return self.DEFAULT_SETTINGS.copy()
    
    def _save_settings(self, settings: Dict[str, Any] = None) -> None:
        """
        保存设置到文件
        
        Args:
            settings: 要保存的设置字典，如果为None则保存当前设置
        """
        if settings is None:
            settings = self.settings
        
        try:
            # 确保配置目录存在
            os.makedirs(self.config_dir, exist_ok=True)
            
            with open(self.settings_file, 'w', encoding='utf-8') as f:
                json.dump(settings, f, ensure_ascii=False, indent=2)
        except IOError as e:
            print(f"错误: 保存设置文件失败: {e}")
    
    def get_delimiter(self) -> str:
        """
        获取当前分隔符
        
        Returns:
            当前分隔符字符串
        """
        return self.settings.get('delimiter', self.DEFAULT_SETTINGS['delimiter'])
    
    def set_delimiter(self, delimiter: str) -> None:
        """
        设置分隔符并保存
        
        Args:
            delimiter: 新的分隔符字符串
        """
        if not delimiter:
            raise ValueError("分隔符不能为空")
        
        self.settings['delimiter'] = delimiter
        self._save_settings()
    
    def save_autocommit_config(self, db_config: Dict[str, Any], enabled: bool) -> bool:
        """保存autocommit配置到数据库配置文件"""
        try:
            if not db_config:
                print("错误: 无法获取当前数据库配置")
                return False

            # 读取数据库配置文件（使用当前配置目录）
            config_path = os.path.join(self.config_dir, 'databases.json')
            if not os.path.exists(config_path):
                print(f"错误: 数据库配置文件不存在: {config_path}")
                return False
            
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            db_list = config.get('databases', [])
            if not db_list:
                print("错误: 数据库配置为空")
                return False

            def normalize_str(value: Any) -> Any:
                return value.strip().lower() if isinstance(value, str) else value

            def normalize_type(db_type: Any) -> str:
                db_type = normalize_str(db_type) or ""
                return "postgresql" if db_type == "postgres" else db_type

            def db_identity(db_item: Dict[str, Any]) -> tuple:
                db_type = normalize_type(db_item.get('type'))
                base = (
                    db_type,
                    normalize_str(db_item.get('host')),
                    db_item.get('port'),
                    normalize_str(db_item.get('username')),
                )
                if db_type == 'oracle':
                    extra = (
                        normalize_str(db_item.get('service_name')),
                        normalize_str(db_item.get('mode')),
                        normalize_str(db_item.get('sys_mode')),
                    )
                else:
                    extra = (normalize_str(db_item.get('database')),)
                return base + extra

            # 优先使用 ID 匹配
            found = False
            target_id = db_config.get('id')
            if target_id is not None:
                for db in db_list:
                    if db.get('id') == target_id:
                        db['autocommit_dml'] = enabled
                        found = True
                        break

            # 其次使用稳定字段匹配
            if not found:
                target_identity = db_identity(db_config)
                matches = [db for db in db_list if db_identity(db) == target_identity]
                if len(matches) == 1:
                    matches[0]['autocommit_dml'] = enabled
                    found = True
                elif len(matches) > 1:
                    print("警告: 匹配到多个数据库配置，无法确定要更新的配置")
                    return False

            # 最后尝试用 name + type 匹配
            if not found:
                target_name = normalize_str(db_config.get('name'))
                target_type = normalize_type(db_config.get('type'))
                matches = [
                    db for db in db_list
                    if normalize_str(db.get('name')) == target_name
                    and normalize_type(db.get('type')) == target_type
                ]
                if len(matches) == 1:
                    matches[0]['autocommit_dml'] = enabled
                    found = True
                elif len(matches) > 1:
                    print("警告: 名称重复，无法确定要更新的配置")
                    return False

            if not found:
                print("警告: 未找到匹配的数据库配置")
                return False

            # 写回配置文件
            with open(config_path, 'w', encoding='utf-8') as f:
                json.dump(config, f, ensure_ascii=False, indent=2)
            
            return True
        except Exception as e:
            print(f"保存autocommit配置失败: {e}")
            return False
    
    def get_setting(self, key: str, default: Any = None) -> Any:
        """
        获取指定设置项
        
        Args:
            key: 设置项的键
            default: 如果键不存在时返回的默认值
            
        Returns:
            设置项的值
        """
        return self.settings.get(key, default)
    
    def set_setting(self, key: str, value: Any) -> None:
        """
        设置指定设置项并保存
        
        Args:
            key: 设置项的键
            value: 设置项的值
        """
        self.settings[key] = value
        self._save_settings()
