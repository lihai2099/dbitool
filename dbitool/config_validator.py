"""配置验证模块"""
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field


@dataclass
class DatabaseConfig:
    """数据库配置数据类，用于验证和类型检查"""
    id: Optional[int] = None
    name: str = ""
    type: str = ""
    host: str = ""
    port: int = 0
    username: str = ""
    password: str = ""
    description: str = ""
    priority: int = 0
    
    # Oracle 特有字段
    mode: Optional[str] = None
    service_name: Optional[str] = None
    sys_mode: Optional[str] = None
    force_thick_mode: Optional[bool] = None
    oracle_client_lib_dir: Optional[str] = None
    
    # MySQL 特有字段
    database: Optional[str] = None
    charset: Optional[str] = None
    
    # PostgreSQL 特有字段
    sslmode: Optional[str] = None
    
    # 通用字段
    autocommit_dml: Optional[bool] = None
    
    def __post_init__(self):
        """验证配置的有效性"""
        # 验证数据库类型
        valid_types = ['oracle', 'mysql', 'postgresql', 'postgres']
        if self.type.lower() not in valid_types:
            raise ValueError(
                f"数据库 '{self.name}': "
                f"不支持的数据库类型 '{self.type}'。"
                f"支持的类型: {', '.join(valid_types)}"
            )
        
        # 验证端口号
        if not isinstance(self.port, int) or not (1 <= self.port <= 65535):
            raise ValueError(
                f"数据库 '{self.name}': "
                f"无效的端口号 {self.port}。端口号必须在 1-65535 之间"
            )
        
        # 验证必填字段
        if not self.name or not self.name.strip():
            raise ValueError("数据库配置: name 字段不能为空")
        
        if not self.host or not self.host.strip():
            raise ValueError(
                f"数据库 '{self.name}': host 字段不能为空"
            )
        
        if not self.username or not self.username.strip():
            raise ValueError(
                f"数据库 '{self.name}': username 字段不能为空"
            )
        
        # 验证权重
        if not isinstance(self.priority, int) or self.priority < 0:
            raise ValueError(
                f"数据库 '{self.name}': "
                f"priority 必须是非负整数，当前值: {self.priority}"
            )
        
        # 验证 Oracle 特有字段
        if self.type.lower() == 'oracle':
            if self.mode and self.mode not in ['traditional', 'cdb', 'pdb']:
                raise ValueError(
                    f"数据库 '{self.name}': "
                    f"无效的 Oracle 模式 '{self.mode}'。"
                    f"支持的模式: traditional, cdb, pdb"
                )
            
            if self.sys_mode and self.sys_mode not in ['sysdba', 'sysoper']:
                raise ValueError(
                    f"数据库 '{self.name}': "
                    f"无效的 sys_mode '{self.sys_mode}'。"
                    f"支持的模式: sysdba, sysoper"
                )
            
            if not self.service_name:
                raise ValueError(
                    f"数据库 '{self.name}': "
                    f"Oracle 数据库必须指定 service_name"
                )
        
        # 验证 MySQL 特有字段
        if self.type.lower() == 'mysql':
            if not self.database:
                raise ValueError(
                    f"数据库 '{self.name}': "
                    f"MySQL 数据库必须指定 database"
                )
        
        # 验证 PostgreSQL 特有字段
        if self.type.lower() in ['postgresql', 'postgres']:
            if not self.database:
                raise ValueError(
                    f"数据库 '{self.name}': "
                    f"PostgreSQL 数据库必须指定 database"
                )


@dataclass
class ShortcutConfig:
    """快捷SQL配置数据类，用于验证和类型检查"""
    sqlkey: str
    describe: str
    sql: Optional[str] = None
    sql_file: Optional[str] = None
    parameter: Optional[str] = None
    condition: Optional[str] = None
    required: Optional[bool] = None
    parameters: Optional[List[Dict[str, Any]]] = None
    
    def __post_init__(self):
        """验证快捷SQL配置的有效性"""
        # 验证必填字段
        if not self.sqlkey or not self.sqlkey.strip():
            raise ValueError("快捷SQL配置: sqlkey 字段不能为空")
        
        if not self.describe or not self.describe.strip():
            raise ValueError(
                f"快捷SQL '{self.sqlkey}': describe 字段不能为空"
            )
        
        # 验证 sql 和 sql_file 至少有一个
        if not self.sql and not self.sql_file:
            raise ValueError(
                f"快捷SQL '{self.sqlkey}': "
                f"必须指定 sql 或 sql_file 中的至少一个"
            )
        
        # 如果同时指定了 sql 和 sql_file，发出警告（但不报错）
        if self.sql and self.sql_file:
            # 这里只是记录，不抛出异常，因为 sql_file 会覆盖 sql
            pass
        
        has_multi_params = self.parameters is not None
        has_single_param = bool(self.parameter) or bool(self.condition)

        # 不允许新旧参数结构混用
        if has_multi_params and has_single_param:
            raise ValueError(
                f"快捷SQL '{self.sqlkey}': "
                f"不允许同时使用 parameters 与 parameter/condition"
            )

        # 校验新参数结构
        if has_multi_params:
            if not isinstance(self.parameters, list) or len(self.parameters) == 0:
                raise ValueError(
                    f"快捷SQL '{self.sqlkey}': "
                    f"parameters 必须是非空列表"
                )

            seen_names = set()
            for idx, param in enumerate(self.parameters):
                if not isinstance(param, dict):
                    raise ValueError(
                        f"快捷SQL '{self.sqlkey}': "
                        f"parameters[{idx}] 必须是对象"
                    )

                name = (param.get('name') or '').strip()
                condition = (param.get('condition') or '').strip()

                if not name:
                    raise ValueError(
                        f"快捷SQL '{self.sqlkey}': "
                        f"parameters[{idx}] 缺少 name"
                    )

                if not condition:
                    raise ValueError(
                        f"快捷SQL '{self.sqlkey}': "
                        f"parameters[{idx}] 缺少 condition"
                    )

                if name in seen_names:
                    raise ValueError(
                        f"快捷SQL '{self.sqlkey}': "
                        f"parameters 中 name 重复: {name}"
                    )

                seen_names.add(name)

                if 'required' in param and not isinstance(param.get('required'), bool):
                    raise ValueError(
                        f"快捷SQL '{self.sqlkey}': "
                        f"parameters[{idx}].required 必须是布尔值"
                    )

            return

        # 校验旧参数结构
        if self.parameter and not self.condition:
            raise ValueError(
                f"快捷SQL '{self.sqlkey}': "
                f"指定了 parameter 但缺少 condition"
            )
        
        if self.condition and not self.parameter:
            raise ValueError(
                f"快捷SQL '{self.sqlkey}': "
                f"指定了 condition 但缺少 parameter"
            )

        if self.required and not self.parameter:
            raise ValueError(
                f"快捷SQL '{self.sqlkey}': "
                f"required=true 但未指定 parameter"
            )


def validate_databases(databases: List[Dict]) -> List[DatabaseConfig]:
    """
    验证并转换数据库配置列表
    
    Args:
        databases: 原始数据库配置字典列表
    
    Returns:
        验证后的 DatabaseConfig 对象列表
    
    Raises:
        ValueError: 配置验证失败时
    """
    if not databases:
        raise ValueError("数据库配置列表不能为空")
    
    validated = []
    seen_ids = set()
    seen_names = set()
    
    for idx, db in enumerate(databases):
        try:
            # 检查必需的顶级字段（id不再是必需的）
            required_fields = ['name', 'type', 'host', 'port', 'username', 'password']
            missing_fields = [f for f in required_fields if f not in db]
            
            if missing_fields:
                db_name = db.get('name', f'索引 {idx}')
                raise ValueError(
                    f"数据库 '{db_name}': "
                    f"缺少必需字段: {', '.join(missing_fields)}"
                )
            
            # 创建并验证配置对象
            config = DatabaseConfig(**db)
            
            # ID唯一性检查已移除，因为ID将自动生成
            
            # 检查名称唯一性（警告，不报错）
            if config.name in seen_names:
                print(
                    f"警告: 数据库名称 '{config.name}' 重复，"
                    f"建议使用唯一的名称以便区分"
                )
            seen_names.add(config.name)
            
            validated.append(config)
            
        except TypeError as e:
            db_name = db.get('name', f'索引 {idx}')
            raise ValueError(
                f"数据库 '{db_name}': 配置格式错误 - {str(e)}"
            )
    
    return validated


def validate_shortcuts(shortcuts: List[Dict]) -> List[ShortcutConfig]:
    """
    验证并转换快捷SQL配置列表
    
    Args:
        shortcuts: 原始快捷SQL配置字典列表
    
    Returns:
        验证后的 ShortcutConfig 对象列表
    
    Raises:
        ValueError: 配置验证失败时
    """
    if not shortcuts:
        # 空的快捷SQL列表是允许的
        return []
    
    validated = []
    seen_keys = set()
    seen_keys_lower = {}
    
    field_names = set(ShortcutConfig.__dataclass_fields__.keys())
    for idx, shortcut in enumerate(shortcuts):
        try:
            # 检查必需的顶级字段
            required_fields = ['sqlkey', 'describe']
            missing_fields = [f for f in required_fields if f not in shortcut]
            
            if missing_fields:
                sqlkey = shortcut.get('sqlkey', f'索引 {idx}')
                raise ValueError(
                    f"快捷SQL '{sqlkey}': "
                    f"缺少必需字段: {', '.join(missing_fields)}"
                )
            
            # 创建并验证配置对象（忽略未知字段，提高健壮性）
            sanitized = {k: v for k, v in shortcut.items() if k in field_names}
            config = ShortcutConfig(**sanitized)
            
            # 检查 sqlkey 唯一性（区分大小写）
            if config.sqlkey in seen_keys:
                raise ValueError(
                    f"快捷SQL '{config.sqlkey}': "
                    f"sqlkey 重复，每个快捷SQL必须有唯一的 sqlkey"
                )
            # 检查大小写冲突（不报错，提示用户）
            key_lower = config.sqlkey.lower()
            if key_lower in seen_keys_lower:
                previous_key = seen_keys_lower[key_lower]
                if previous_key != config.sqlkey:
                    print(
                        f"警告: 快捷SQL '{config.sqlkey}' 与 '{previous_key}' "
                        f"仅大小写不同，运行时将发生覆盖"
                    )
            else:
                seen_keys_lower[key_lower] = config.sqlkey

            seen_keys.add(config.sqlkey)
            
            validated.append(config)
            
        except TypeError as e:
            sqlkey = shortcut.get('sqlkey', f'索引 {idx}')
            raise ValueError(
                f"快捷SQL '{sqlkey}': 配置格式错误 - {str(e)}"
            )
    
    return validated


def validate_config_file(config_data: Dict, config_type: str) -> Any:
    """
    验证配置文件的顶层结构
    
    Args:
        config_data: 配置文件的字典数据
        config_type: 配置类型 ('databases' 或 'shortcuts')
    
    Returns:
        验证后的配置对象列表
    
    Raises:
        ValueError: 配置验证失败时
    """
    if config_type == 'databases':
        if 'databases' not in config_data:
            raise ValueError(
                "数据库配置文件格式错误: 缺少顶层 'databases' 字段"
            )
        return validate_databases(config_data['databases'])
    
    elif config_type == 'shortcuts':
        if 'shortcuts' not in config_data:
            raise ValueError(
                "快捷SQL配置文件格式错误: 缺少顶层 'shortcuts' 字段"
            )
        return validate_shortcuts(config_data['shortcuts'])
    
    else:
        raise ValueError(f"未知的配置类型: {config_type}")
