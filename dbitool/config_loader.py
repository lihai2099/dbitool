"""配置加载模块"""
import json
import os
import sys
from typing import Dict, List
from .utils import PasswordManager
from .config_validator import validate_databases, validate_shortcuts


class ConfigLoader:
    """配置文件加载器"""
    
    @staticmethod
    def get_config_dir() -> str:
        """
        获取配置文件目录的绝对路径
        支持开发环境和PyInstaller打包环境
        """
        # 检查是否为PyInstaller打包后的可执行文件
        if getattr(sys, 'frozen', False) or hasattr(sys, '_MEIPASS'):
            # PyInstaller环境：配置目录在可执行文件同级目录下的config文件夹
            application_path = os.path.dirname(sys.executable)
            config_dir = os.path.join(application_path, 'config')
        else:
            # 开发环境：配置目录在当前文件的上级目录下的config文件夹
            config_dir = os.path.join(os.path.dirname(__file__), '..', 'config')
        
        # 确保返回绝对路径
        config_dir = os.path.abspath(config_dir)
        
        return config_dir
    
    def __init__(self, config_dir: str = None):
        if config_dir is None:
            config_dir = self.get_config_dir()
        self.config_dir = config_dir
        self.password_manager = PasswordManager()

    
    def load_databases(self) -> List[Dict]:
        """加载数据库连接配置"""
        config_file = os.path.join(self.config_dir, 'databases.json')
        
        if not os.path.exists(config_file):
            raise FileNotFoundError(f"配置文件不存在: {config_file}")
        
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            raise ValueError(f"配置文件 JSON 格式错误: {config_file}\n错误: {e}")
        
        # 验证配置结构和内容
        try:
            validate_databases(data.get('databases', []))
        except ValueError as e:
            raise ValueError(f"数据库配置验证失败:\n{e}")
        
        databases = data.get('databases', [])
        
        # 排序数据库：先按类型分组，再按权重降序排序
        # 类型顺序: oracle -> mysql -> postgresql
        type_order = {'oracle': 0, 'mysql': 1, 'postgresql': 2, 'postgres': 2}
        
        def sort_key(db):
            db_type = db.get('type', '').lower()
            type_priority = type_order.get(db_type, 999)
            weight = db.get('priority', 0)
            return (type_priority, -weight)  # 类型升序，权重降序
        
        databases.sort(key=sort_key)
        
        # 自动生成连续的ID
        for idx, db in enumerate(databases, start=1):
            db['id'] = idx
        
        needs_save = False
        
        # 处理密码
        for db in databases:
            if 'password' in db:
                password = db['password']
                # 检查是否加密
                if self.password_manager.is_likely_encrypted(password):
                    # 是密文（或看起来像密文），尝试解密
                    key = self.password_manager.get_existing_key()
                    if not key:
                        db_name = db.get('name', '未知数据库')
                        print(
                            f"提示: 数据库 '{db_name}' 的密码已加密，但未找到解密密钥文件 "
                            f"{self.password_manager.KEY_FILE}。当前使用的账号可能不正确，"
                            "无法找到密码解密的 key 文件。"
                        )
                    else:
                        try:
                            db['password'] = self.password_manager.decrypt_with_key(password, key)
                        except Exception:
                            db_name = db.get('name', '未知数据库')
                            print(
                                f"提示: 数据库 '{db_name}' 的密码已加密，但当前账号对应的密钥文件 "
                                "无法正确解密密码，请确认账号是否正确。"
                            )
                else:
                    # 确实是明文，需要加密
                    needs_save = True
        
        # 如果有明文密码，保存加密后的配置
        if needs_save:
            try:
                self.save_databases(databases)
                print("提示: 已自动加密配置文件中的明文密码")
            except Exception as e:
                print(f"警告: 自动加密密码失败: {e}")
        
        return databases
    
    def load_shortcuts(self, db_type: str) -> List[Dict]:
        """加载快捷SQL配置"""
        # 规范化数据库类型名称
        if db_type == 'postgres':
            db_type = 'postgresql'
            
        config_file = os.path.join(self.config_dir, f'{db_type}_shortcuts.json')
        
        # 调试输出：显示配置目录和文件路径
        # if getattr(sys, 'frozen', False):
        #     print(f"[DEBUG] Config目录: {self.config_dir}")
        #     print(f"[DEBUG] 查找文件: {config_file}")
        #     print(f"[DEBUG] 文件存在: {os.path.exists(config_file)}")

        
        if not os.path.exists(config_file):
            print(f"警告: 快捷SQL配置文件不存在: {config_file}")
            return []
        
        try:
            with open(config_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except json.JSONDecodeError as e:
            print(f"警告: 快捷SQL配置文件 JSON 格式错误: {config_file}")
            print(f"错误: {e}")
            return []

        
        shortcuts = data.get('shortcuts', [])
        
        # 验证快捷SQL配置
        try:
            validate_shortcuts(shortcuts)
        except ValueError as e:
            print(f"警告: 快捷SQL配置验证失败:")
            print(f"{e}")
            print(f"将跳过加载此配置文件")
            return []
        
        # 处理外部SQL文件引用
        for shortcut in shortcuts:
            if 'sql_file' in shortcut and shortcut['sql_file']:
                # 获取SQL文件路径，支持相对路径（相对于config目录）
                sql_path = shortcut['sql_file']
                if not os.path.isabs(sql_path):
                    sql_path = os.path.join(self.config_dir, sql_path)
                
                if os.path.exists(sql_path):
                    try:
                        with open(sql_path, 'r', encoding='utf-8') as f:
                            shortcut['sql'] = f.read().strip()
                    except Exception as e:
                        print(f"警告: 读取SQL文件失败 {sql_path}: {e}")
                        # 如果读取失败且没有sql字段，设置为空字符串防止报错
                        if 'sql' not in shortcut:
                            shortcut['sql'] = ""
                else:
                    print(f"警告: SQL文件不存在: {sql_path}")
                    if 'sql' not in shortcut:
                        shortcut['sql'] = ""
        
        return shortcuts
    
    def save_databases(self, databases: List[Dict]) -> None:
        """保存数据库连接配置（密码加密）"""
        config_file = os.path.join(self.config_dir, 'databases.json')
        
        # 加密密码
        databases_copy = []
        for db in databases:
            db_copy = db.copy()
            if 'password' in db_copy:
                password = db_copy['password']
                # 只有当密码看起来不是加密格式时才进行加密
                # 这样可以防止对已经是密文的密码（例如因密钥不匹配而未解密的）再次加密
                if not self.password_manager.is_likely_encrypted(password):
                    db_copy['password'] = self.password_manager.encrypt(password)
            databases_copy.append(db_copy)
        
        with open(config_file, 'w', encoding='utf-8') as f:
            json.dump({'databases': databases_copy}, f, ensure_ascii=False, indent=2)
