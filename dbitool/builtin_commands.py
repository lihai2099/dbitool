"""内置命令模块"""
from typing import Dict, List
from .connection_manager import ConnectionManager
from .result_formatter import ResultFormatter
from .settings_manager import SettingsManager
from .adapters.oracle import OracleAdapter


class BuiltinCommands:
    """内置命令处理器"""
    
    def __init__(self, conn_manager: ConnectionManager, formatter: ResultFormatter, 
                 settings_manager: SettingsManager):
        self.conn_manager = conn_manager
        self.formatter = formatter
        self.settings_manager = settings_manager
        
        # 注册内置命令
        self.commands = {
            'desc': self.cmd_desc,
            'gettabsql': self.cmd_gettabsql,
            'getviewsql': self.cmd_getviewsql,
            'findtab': self.cmd_findtab,
            'findobj': self.cmd_findobj,
            'help': self.cmd_help,
            'clear': self.cmd_clear,
            'setformat': self.cmd_setformat,
            'setdelimiter': self.cmd_setdelimiter,
            'autocommit': self.cmd_autocommit,
            'chg': self.cmd_chg,
            # Oracle PDB/CDB专用命令
            'showpdbs': self.cmd_showpdbs,
            'switchpdb': self.cmd_switchpdb,
            'currentpdb': self.cmd_currentpdb,
            'goback': self.cmd_goback,
        }
    
    def is_builtin_command(self, command: str) -> bool:
        """判断是否为内置命令"""
        cmd_parts = command.strip().split()
        if not cmd_parts:
            return False
        return cmd_parts[0].lower() in self.commands
    
    def execute(self, command: str) -> bool:
        """执行内置命令，返回是否成功"""
        cmd_parts = command.strip().split(maxsplit=1)
        if not cmd_parts:
            return False
        
        cmd_name = cmd_parts[0].lower()
        cmd_arg = cmd_parts[1] if len(cmd_parts) > 1 else ""
        
        if cmd_name in self.commands:
            try:
                self.commands[cmd_name](cmd_arg)
                return True
            except Exception as e:
                print(f"执行命令失败: {e}")
                return False
        
        return False
    
    def cmd_desc(self, arg: str) -> None:
        """desc命令：获取表结构"""
        if not arg:
            print("用法: desc table_name")
            return
        
        # 去除可能的分号
        table_name = arg.strip().rstrip(';').strip()
        columns, rows = self.conn_manager.adapter.get_table_structure(table_name)
        
        # 检查是否找到表
        if not rows:
            print(f"错误: 表 '{table_name}' 不存在或无权限访问")
            return
        
        self.formatter.display(columns, rows)
    
    def cmd_gettabsql(self, arg: str) -> None:
        """gettabsql命令：获取表的DDL"""
        if not arg:
            print("用法: gettabsql table_name")
            return
        
        # 去除可能的分号
        table_name = arg.strip().rstrip(';').strip()
        ddl = self.conn_manager.adapter.get_table_ddl(table_name)
        self.formatter.display_ddl(ddl)
    
    def cmd_getviewsql(self, arg: str) -> None:
        """getviewsql命令：获取视图的DDL"""
        if not arg:
            print("用法: getviewsql view_name")
            return
        
        # 去除可能的分号
        view_name = arg.strip().rstrip(';').strip()
        ddl = self.conn_manager.adapter.get_view_ddl(view_name)
        self.formatter.display_ddl(ddl)
    
    def cmd_findtab(self, arg: str) -> None:
        """findtab命令：模糊查找表"""
        if not arg:
            print("用法: findtab pattern")
            return
        
        # 去除可能的分号
        pattern = arg.strip().rstrip(';').strip()
        columns, rows = self.conn_manager.adapter.find_tables(pattern)
        self.formatter.display(columns, rows)
    
    def cmd_findobj(self, arg: str) -> None:
        """findobj命令：模糊查找对象"""
        if not arg:
            print("用法: findobj pattern")
            return
        
        # 去除可能的分号
        pattern = arg.strip().rstrip(';').strip()
        columns, rows = self.conn_manager.adapter.find_objects(pattern)
        self.formatter.display(columns, rows)
    
    def cmd_chg(self, arg: str) -> None:
        """chg命令：切换当前schema（仅Oracle）"""
        # 检查是否是Oracle数据库
        if self.conn_manager.adapter.db_type.lower() != 'oracle':
            print("错误: chg命令仅适用于Oracle数据库")
            return
        
        if not arg:
            # 显示当前schema
            sql = "SELECT SYS_CONTEXT('USERENV', 'CURRENT_SCHEMA') FROM dual"
            try:
                columns, cursor = self.conn_manager.adapter.execute(sql, ())
                rows = list(cursor) if cursor else []
                if rows:
                    print(f"当前SCHEMA: {rows[0][0]}")
            except Exception as e:
                print(f"获取当前SCHEMA失败: {e}")
            return
        
        # 去除可能的分号
        schema_name = arg.strip().rstrip(';').strip().upper()
        
        # 执行ALTER SESSION
        sql = f"ALTER SESSION SET CURRENT_SCHEMA={schema_name}"
        try:
            self.conn_manager.adapter.execute(sql, ())
            print(f"已切换到SCHEMA: {schema_name}")
        except Exception as e:
            print(f"切换SCHEMA失败: {e}")
    
    def cmd_help(self, arg: str) -> None:
        """help命令：显示帮助信息"""
        help_text = """
========== DBI Tool 帮助 ==========

通用命令:
  desc <表名>              查看表结构          gettabsql <表名>         获取表DDL
  findtab <模式>           查找表              findobj <模式>           查找对象
  setformat [模式]         设置显示格式        @<文件名>                执行SQL文件
  cd [路径]                改变目录            !<shell命令>             执行Shell命令
  /keyword [all]           搜索历史命令        switch [id]              切换数据库
  showdb                   显示所有数据库      finddb <关键词>          搜索数据库
  showsql [快捷键]         显示快捷SQL         findsql <关键词>         搜索快捷SQL
  autocommit [on|off]      自动提交设置        setdelimiter [分隔符]    设置分隔符
  clear                    清屏                help                     显示帮助
  exit/quit                退出程序

Oracle专用命令:
  showpdbs                 显示PDB列表         switchpdb <PDB名>        切换PDB
  currentpdb               显示当前PDB         goback                   返回CDB$ROOT
  chg [schema]             切换SCHEMA

数据导出/导入:
  load to <文件> <SQL>                         - 导出查询结果到文件
  load from <文件> insert into <表> [(<列>)]   - 从文件导入数据

显示格式:
  setformat auto           - 智能判断（默认）   setformat horizontal     - 强制表格显示
  setformat vertical       - 强制列显示
  
  SQL语句可以 \\G 或 \\T 结尾来临时改变显示格式:
    SELECT * FROM users \\G   - 本次查询使用列显示
    SELECT * FROM users \\T   - 本次查询使用表格显示

快捷SQL:
  使用配置的快捷键执行预定义SQL，例如: tabspace [参数]
  需要打印SQL时，在命令末尾加 --sql，例如: tabspace [参数] --sql
  支持引用外部SQL文件（配置 sql_file）

示例:
  desc users;                              - 查看users表结构
  /select all                              - 显示所有包含select的历史命令
  chg SDC                                  - 切换到SDC schema (Oracle)
  !ls -lrt                                 - 执行shell命令
  load to data.txt select * from users;    - 导出数据
"""
        print(help_text)
    
    def cmd_clear(self, arg: str) -> None:
        """clear命令：清屏"""
        import os
        os.system('clear' if os.name == 'posix' else 'cls')
    
    def cmd_setformat(self, arg: str) -> None:
        """setformat命令：设置结果显示格式"""
        if not arg:
            current_mode = self.formatter.get_display_mode()
            print(f"\n当前显示模式: {current_mode}")
            print("\n可用的显示模式:")
            print("  auto       - 自动模式（根据表格宽度和终端宽度智能判断）")
            print("  horizontal - 强制行显示（表格模式）")
            print("  vertical   - 强制列显示（每行一个字段）")
            print("\n用法: setformat <mode>")
            print("示例: setformat horizontal")
            return
        
        # 去除可能的分号
        mode = arg.strip().rstrip(';').strip()
        
        if self.formatter.set_display_mode(mode):
            print(f"显示模式已设置为: {mode}")
        else:
            print(f"无效的显示模式: {mode}")
            print("可用模式: auto, horizontal, vertical")
    
    def cmd_setdelimiter(self, arg: str) -> None:
        """setdelimiter命令：设置或查看分隔符"""
        if not arg:
            # 显示当前分隔符
            current = self.settings_manager.get_delimiter()
            print(f"\n当前分隔符: {current}")
            print("\n用法: setdelimiter <分隔符>")
            print("示例: setdelimiter |")
            print("示例: setdelimiter ,")
            print("\n提示: 分隔符用于 load to 和 load from 命令")
            return
        
        # 去除可能的分号
        delimiter = arg.strip().rstrip(';').strip()
        
        try:
            self.settings_manager.set_delimiter(delimiter)
            print(f"✓ 分隔符已设置为: {delimiter}")
        except ValueError as e:
            print(f"错误: {e}")
    
    # ========== Oracle PDB/CDB专用命令 ==========
    
    def cmd_showpdbs(self, arg: str) -> None:
        """showpdbs命令：显示所有PDB"""
        if not isinstance(self.conn_manager.adapter, OracleAdapter):
            print("此命令仅适用于Oracle数据库")
            return
        
        try:
            columns, rows = self.conn_manager.adapter.list_pdbs()
            self.formatter.display(columns, rows)
        except Exception as e:
            print(f"获取PDB列表失败: {e}")
            print("提示: 此命令需要在CDB模式下使用，且需要相应权限")
    
    def cmd_switchpdb(self, arg: str) -> None:
        """switchpdb命令：切换到指定PDB"""
        if not isinstance(self.conn_manager.adapter, OracleAdapter):
            print("此命令仅适用于Oracle数据库")
            return
        
        if not arg:
            print("用法: switchpdb pdb_name")
            return
        
        # 去除可能的分号
        pdb_name = arg.strip().rstrip(';').strip()
        success = self.conn_manager.adapter.switch_container(pdb_name)
        
        if success:
            print(f"已切换到容器: {pdb_name}")
        else:
            print(f"切换容器失败")
    
    def cmd_currentpdb(self, arg: str) -> None:
        """currentpdb命令：显示当前容器"""
        if not isinstance(self.conn_manager.adapter, OracleAdapter):
            print("此命令仅适用于Oracle数据库")
            return
        
        container = self.conn_manager.adapter.get_current_container()
        print(f"当前容器: {container}")
    
    def cmd_goback(self, arg: str) -> None:
        """goback命令：切换回CDB$ROOT"""
        if not isinstance(self.conn_manager.adapter, OracleAdapter):
            print("此命令仅适用于Oracle数据库")
            return
        
        success = self.conn_manager.adapter.go_back_to_root()
        
        if not success:
            print(f"切换回CDB失败")
    
    def cmd_autocommit(self, arg: str) -> None:
        """autocommit命令：设置DML自动提交"""
        if not self.conn_manager.adapter:
            print("错误: 未连接到数据库")
            return
        
        args_lower = arg.lower()
        
        # 无参数 - 显示当前状态
        if not arg:
            current_status = "开启" if self.conn_manager.adapter._autocommit_dml else "关闭"
            
            # 获取当前数据库的默认配置
            current_db = self.conn_manager.current_config
            default_status = "开启" if current_db and current_db.get('autocommit_dml', False) else "关闭"
            
            print(f"当前会话自动提交状态: {current_status}")
            print(f"配置默认自动提交状态: {default_status}")
            print("\n使用方法:")
            print("  autocommit on              - 开启自动提交(仅当前会话)")
            print("  autocommit off             - 关闭自动提交(仅当前会话)")
            print("  autocommit default on      - 设置默认为开启(持久化)")
            print("  autocommit default off     - 设置默认为关闭(持久化)")
            return
        
        # 处理 "default on" 或 "default off"
        if args_lower.startswith('default '):
            default_value = args_lower[8:].strip()  # 去掉 "default "
            
            if default_value not in ('on', 'off'):
                print("错误: 参数必须是 'on' 或 'off'")
                print("用法: autocommit default [on|off]")
                return
            
            enabled = (default_value == 'on')
            
            # 更新当前数据库配置
            current_db = self.conn_manager.current_config
            if not current_db:
                print("错误: 无法获取当前数据库配置")
                return
            
            # 更新配置
            current_db['autocommit_dml'] = enabled
            
            # 保存到配置文件 - 需要通过settings_manager
            if self.settings_manager.save_autocommit_config(current_db, enabled):
                status = "开启" if enabled else "关闭"
                print(f"✓ 已将数据库 '{current_db['name']}' 的默认自动提交设置为: {status}")
                print("提示: 下次连接时将自动应用此设置")
                
                # 同时应用到当前会话
                self.conn_manager.adapter.set_autocommit(enabled)
                print(f"✓ 当前会话自动提交已{status}")
            else:
                print("✗ 保存配置失败")
            return
        
        # 处理 "on" 或 "off" (仅当前会话)
        if args_lower not in ('on', 'off'):
            print("错误: 参数必须是 'on' 或 'off'")
            print("用法: autocommit [on|off]")
            print("或者: autocommit default [on|off]  (持久化设置)")
            return
        
        enabled = (args_lower == 'on')
        self.conn_manager.adapter.set_autocommit(enabled)
        status = "开启" if enabled else "关闭"
        print(f"✓ 自动提交已{status} (仅当前会话)")
        print("提示: 使用 'autocommit default on/off' 可持久化此设置")
