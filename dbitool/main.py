"""DBI Tool - 数据库交互工具主程序"""
import os
import sys
import argparse
import re
import signal
import atexit
from prompt_toolkit import prompt
from prompt_toolkit.history import FileHistory

from .config_loader import ConfigLoader
from .connection_manager import ConnectionManager
from .command_handler import CommandHandler
from .result_formatter import ResultFormatter
from .adapters.oracle import OracleAdapter
from .utils import check_and_handle_transaction, display_width, pad_to_width
from .connection_pool import get_global_pool


def main():
    """主程序入口"""
    # 解析命令行参数
    # 解析命令行参数
    parser = argparse.ArgumentParser(description='DBI Tool - 数据库交互工具')
    parser.add_argument('-d', '--database', help='指定要连接的数据库ID或名称')
    parser.add_argument('-s', '--silent', action='store_true', help='静默模式，只输出SQL执行结果')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('-e', '--execute', help='执行单条SQL语句')
    group.add_argument('-f', '--file', help='执行SQL脚本文件')
    parser.add_argument('-o', '--output', help='将执行结果重定向到文件')
    parser.add_argument('-M', '--mode', choices=['auto', 'horizontal', 'vertical'], help='指定输出格式: auto(自动), horizontal(行格式/表格), vertical(列格式)')
    
    args = parser.parse_args()
    
    # 注册清理函数，确保程序退出时清理连接池
    def cleanup_on_exit():
        """程序退出时的清理函数"""
        try:
            get_global_pool().close_all()
        except Exception:
            pass  # 忽略清理时的错误
    
    # 注册 atexit 清理（正常退出和异常退出都会调用）
    atexit.register(cleanup_on_exit)
    
    # 不注册全局 SIGINT 处理器，让 Python 的 KeyboardInterrupt 异常机制正常工作
    # 这样在结果打印时按 Ctrl+C 会抛出 KeyboardInterrupt，被 result_formatter 捕获
    # 只在真正需要退出时（如主循环的 KeyboardInterrupt 处理）才调用 cleanup_on_exit
    
    # 注册 SIGTERM 处理器用于优雅关闭
    def sigterm_handler(signum, frame):
        """SIGTERM 信号处理函数"""
        print("\n\n程序被终止，正在清理资源...")
        cleanup_on_exit()
        sys.exit(0)
    
    signal.signal(signal.SIGTERM, sigterm_handler)

    if not args.silent:
        print("\n" + "="*60)
        print(" "*20 + "DBI Tool v1.0")
        print(" "*15 + "数据库交互工具")
        print("="*60 + "\n")
    
    # 初始化配置
    config_dir = ConfigLoader.get_config_dir()
    
    try:
        config_loader = ConfigLoader(config_dir)
        
        # 加载配置
        databases = config_loader.load_databases()
        
        if not databases:
            print("错误: 未找到任何数据库配置")
            print(f"请在 {config_dir}/databases.json 中配置数据库连接")
            sys.exit(1)
        
    except FileNotFoundError as e:
        print(f"错误: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"加载配置失败: {e}")
        sys.exit(1)

    # 尝试预初始化 Oracle Thick 模式
    # 防止先使用 Thin 模式后无法切换到 Thick 模式
    try:
        OracleAdapter.check_and_init_global_thick_mode(databases)
    except Exception:
        pass # 忽略所有错误，以免影响非Oracle用户
    
    # 选择数据库
    selected_db = None

    def _safe_exit(message: str = "\n\n再见！") -> None:
        """安全退出，避免重复的 Ctrl+C 导致异常堆栈"""
        try:
            if message:
                print(message)
        except KeyboardInterrupt:
            pass
        raise SystemExit(0)
    
    # 1. 尝试从命令行参数获取数据库
    if args.database:
        # 尝试按ID查找
        try:
            db_id = int(args.database)
            selected_db = next((db for db in databases if db['id'] == db_id), None)
        except ValueError:
            # 按名称查找
            selected_db = next((db for db in databases if db['name'] == args.database), None)
            
        if not selected_db:
            print(f"错误: 未找到数据库 '{args.database}'")
            sys.exit(1)
            
    # 2. 如果没有指定数据库，进入交互式选择
    if not selected_db:
        # 显示数据库列表（按类型分组）
        print("可用的数据库连接：\n")
        
        # 按类型分组
        db_groups = {}
        for db in databases:
            db_type = db.get('type', 'unknown').lower()
            if db_type == 'postgres':
                db_type = 'postgresql'
            if db_type not in db_groups:
                db_groups[db_type] = []
            db_groups[db_type].append(db)
        
        # 按顺序显示各类型
        type_order = ['oracle', 'mysql', 'postgresql']
        type_names = {'oracle': 'Oracle', 'mysql': 'MySQL', 'postgresql': 'PostgreSQL'}
        
        for db_type in type_order:
            if db_type not in db_groups:
                continue
            
            print(f"【{type_names[db_type]}】")
            for db in db_groups[db_type]:
                desc = db.get('description', '')
                priority = db.get('priority', 0)
                priority_info = f"[优先级:{priority}]" if priority != 0 else ""
                # 使用显示宽度对齐
                name_padded = pad_to_width(db['name'], 30)
                desc_padded = pad_to_width(desc, 40)
                print(f"  [{db['id']}] {name_padded} - {desc_padded} {priority_info}")
            print()
        
        while True:
            try:
                choice = input("\n请输入数据库编号连接: ").strip()
                db_id = int(choice)
                selected_db = next((db for db in databases if db['id'] == db_id), None)
                if selected_db:
                    break
                print("无效的编号，请重新输入")
            except ValueError:
                print("请输入有效的数字编号")
            except KeyboardInterrupt:
                _safe_exit()
    
    # 连接数据库
    conn_manager = ConnectionManager()
    try:
        if not args.execute and not args.file and not args.silent:
            print(f"\n正在连接到: {selected_db['name']}...")
        conn_manager.connect(selected_db)
        if not args.execute and not args.file and not args.silent:
            print(f"✓ 已连接到: {selected_db['name']}")
        
        # 如果是Oracle，显示版本和容器信息
        if selected_db['type'] == 'oracle' and isinstance(conn_manager.adapter, OracleAdapter):
            try:
                # 只有在交互模式下才显示详细信息
                if not args.execute and not args.file and not args.silent:
                    container = conn_manager.adapter.get_current_container()
                    print(f"✓ 当前容器: {container}")
                    
                    if conn_manager.adapter.is_cdb():
                        print("✓ 数据库模式: CDB (多租户)")
                    else:
                        print("✓ 数据库模式: 传统模式")
            except:
                pass
        
    except Exception as e:
        print(f"✗ 连接失败: {e}")
        sys.exit(1)
    
    # 加载对应的快捷SQL (仅在交互模式下加载)
    shortcuts = []
    if not args.execute and not args.file:
        try:
            shortcuts = config_loader.load_shortcuts(selected_db['type'])
            if not args.silent:
                print(f"✓ 已加载 {len(shortcuts)} 个快捷SQL命令")
        except Exception as e:
            print(f"警告: 加载快捷SQL失败: {e}")
    
    # 应用autocommit配置
    if 'autocommit_dml' in selected_db and selected_db['autocommit_dml']:
        conn_manager.adapter.set_autocommit(True)
        if not args.execute and not args.file and not args.silent:
            print("✓ 自动提交已启用 (配置默认)")
    
    # 初始化命令处理器
    formatter = ResultFormatter()
    formatter.set_silent(args.silent)
    
    # 设置显示模式
    if args.mode:
        formatter.set_display_mode(args.mode)
    elif args.execute or args.file:
        # 命令行执行模式默认使用行格式（表格）
        formatter.set_display_mode('horizontal')
    else:
        # 交互模式默认使用自动模式
        formatter.set_display_mode('auto')
    
    # 配置Formatter
    if args.output:
        # 如果指定了输出文件，清空文件
        try:
            with open(args.output, 'w', encoding='utf-8') as f:
                pass
            formatter.set_output_file(args.output)
        except Exception as e:
            print(f"错误: 无法打开输出文件: {e}")
            sys.exit(1)
            
    # 如果是非交互模式（execute or file）或者指定了输出文件，禁用分页
    if args.execute or args.file or args.output:
        formatter.set_pagination(False)
        
    handler = CommandHandler(conn_manager, shortcuts, formatter, databases, silent=args.silent)
    
    # 处理命令行执行模式
    if args.execute:
        handler.sql_executor.execute_sql(args.execute)
        conn_manager.close_connection()
        get_global_pool().close_all()
        return

    if args.file:
        handler.sql_executor.execute_file(args.file)
        conn_manager.close_connection()
        get_global_pool().close_all()
        return
    
    print("\n输入 'help' 查看帮助，'exit' 或 'quit' 退出")
    print("提示: SQL语句可以多行输入，以分号(;)结束\n")
    
    # 命令交互循环
    history_file = os.path.expanduser('~/.dbitool_history')
    history = FileHistory(history_file)
    
    sql_buffer = []  # 用于累积多行SQL

    def _load_history_entries(path: str) -> list:
        """读取历史文件，返回完整命令列表（支持多行）"""
        if not os.path.exists(path):
            return []
        entries = []
        current = []
        try:
            with open(path, 'r', encoding='utf-8', errors='ignore') as f:
                for raw_line in f:
                    line = raw_line.rstrip('\n')
                    if line.startswith('+'):
                        content = line[1:]
                        if content.startswith(' '):
                            content = content[1:]
                        current.append(content)
                        continue

                    if not line.strip():
                        if current:
                            entries.append('\n'.join(current).rstrip())
                            current = []
                        continue

                    # 兼容异常或旧格式行
                    if current:
                        entries.append('\n'.join(current).rstrip())
                        current = []
                    entries.append(line.rstrip())

            if current:
                entries.append('\n'.join(current).rstrip())
        except Exception:
            return []
        return entries
    
    while True:
        try:
            # 根据是否在累积SQL来显示不同的提示符
            current_db_name = conn_manager.get_db_name()
            
            # 如果是Oracle数据库，检查是否在PDB中
            prompt_prefix = current_db_name
            if conn_manager.get_db_type() == 'oracle':
                if isinstance(conn_manager.adapter, OracleAdapter):
                    container = conn_manager.adapter.get_current_container()
                    if container and container != 'CDB$ROOT' and container != 'UNKNOWN':
                        prompt_prefix = f"{current_db_name}@{container}"
            
            if sql_buffer:
                prompt_text = f"{' ' * len(prompt_prefix)}  "
            else:
                prompt_text = f"{prompt_prefix}> "
            
            line = prompt(
                prompt_text,
                history=history if not sql_buffer else None  # 只在新命令时记录历史
            ).strip()
            
            # 检查是否是历史搜索命令（以/开头）
            if line.startswith('/') and not sql_buffer:
                # 提取关键词和参数
                parts = line[1:].strip().split(maxsplit=1)
                if not parts:
                    print("用法: /keyword [all]")
                    print("示例: /select        - 查找并预填充最新的select命令")
                    print("示例: /select all    - 显示所有包含select的命令")
                    continue
                
                keyword = parts[0]
                show_all = len(parts) > 1 and parts[1].lower() == 'all'
                
                # 搜索历史
                try:
                    matches = []
                    entries = _load_history_entries(history_file)
                    # 如果只查找一条（用于填充），从最新的开始搜索；如果显示所有，保持原顺序
                    search_entries = reversed(entries) if not show_all else entries
                    for entry in search_entries:
                        entry = entry.strip()
                        if not entry:
                            continue
                        # 跳过以/开头的历史搜索命令本身
                        if entry.startswith('/'):
                            continue
                        if keyword.lower() in entry.lower():
                            if entry not in matches:
                                matches.append(entry)
                                if not show_all:
                                    break
                    
                    if not matches:
                        print(f"未找到包含 '{keyword}' 的历史命令")
                        # 继续下一次循环，让用户可以继续输入
                        continue
                    elif show_all:
                        print(f"\n找到 {len(matches)} 条匹配的历史命令:\n")
                        for i, match in enumerate(matches, 1):
                            if '\n' in match:
                                print(f"{i}.")
                                print(match)
                                print()
                            else:
                                print(f"{i}. {match}")
                        print()
                        # 显示完所有匹配后继续下一次循环，不等待输入
                        continue
                    else:
                        # 只有一条匹配，预填充到输入
                        matched_cmd = matches[0]
                        print(f"找到匹配: {matched_cmd}")
                        print("(已预填充，按回车执行或修改后执行)\n")
                        # 使用递归调用prompt，预填充文本（不记录历史，因为是预填充）
                        line = prompt(
                            prompt_text,
                            history=None,  # 预填充时不记录历史
                            default=matched_cmd
                        ).strip()
                        # 如果用户取消（空行），继续下一次循环
                        if not line:
                            continue
                        # 否则继续处理这个命令
                except Exception as e:
                    print(f"搜索历史失败: {e}")
                    continue
            
            # 如果是空行
            if not line:
                # 如果正在累积SQL，继续
                if sql_buffer:
                    continue
                # 否则忽略
                else:
                    continue
            
            # 如果缓冲区为空，检查是否是立即执行命令
            if not sql_buffer and handler.is_immediate_command(line):
                # 立即执行，不需要分号
                # 检查是否以 \G 或 \T 结尾
                if line.endswith('\\G'):
                    line = line[:-2].strip()
                    old_mode = formatter.get_display_mode()
                    formatter.set_display_mode('vertical')
                    res = handler.handle(line)
                    formatter.set_display_mode(old_mode)
                elif line.endswith('\\T'):
                    line = line[:-2].strip()
                    old_mode = formatter.get_display_mode()
                    formatter.set_display_mode('horizontal')
                    res = handler.handle(line)
                    formatter.set_display_mode(old_mode)
                else:
                    res = handler.handle(line)
                
                if not res:
                    print("\n再见！")
                    conn_manager.close_connection()
                    get_global_pool().close_all()
                    return
                continue
            
            # 将当前行添加到缓冲区
            sql_buffer.append(line)
            
            # 检查是否包含分号、\G 或 \T（表示SQL结束）
            full_command = ' '.join(sql_buffer)
            
            if ';' in full_command or '\\G' in full_command or '\\T' in full_command:
                # 找到结束符，执行命令
                # 使用正则分割，保留分隔符 (; 或 \G 或 \T)
                parts = re.split(r'(;|\\G|\\T)', full_command)
                
                # parts 可能是 ['SELECT 1', ';', ' SELECT 2 ', '\G', '']
                # 每两个元素是一对 (语句, 分隔符)
                for i in range(0, len(parts) - 1, 2):
                    stmt = parts[i].strip()
                    terminator = parts[i+1]
                    
                    if stmt:
                        # 将完整的SQL语句添加到历史记录
                        # 使用换行符连接原始的多行输入，保持格式
                        if len(sql_buffer) > 1:
                            # 多行SQL，保存为多行格式
                            complete_sql = '\n'.join(sql_buffer)
                            # 移除末尾的分隔符
                            if complete_sql.endswith(terminator):
                                complete_sql = complete_sql[:-len(terminator)].rstrip()
                            history.append_string(complete_sql)
                        # 单行SQL已经自动记录到历史，不需要重复添加
                        
                        if terminator == '\\G':
                            # 强制使用列模式
                            old_mode = formatter.get_display_mode()
                            formatter.set_display_mode('vertical')
                            res = handler.handle(stmt)
                            formatter.set_display_mode(old_mode)
                        elif terminator == '\\T':
                            # 强制使用行模式
                            old_mode = formatter.get_display_mode()
                            formatter.set_display_mode('horizontal')
                            res = handler.handle(stmt)
                            formatter.set_display_mode(old_mode)
                        else:
                            res = handler.handle(stmt)
                            
                        if not res:
                            # 检查是否有未提交的事务
                            check_and_handle_transaction(conn_manager)
                            
                            print("\n再见！")
                            conn_manager.close_connection()
                            get_global_pool().close_all()
                            return

                
                # 清空缓冲区
                sql_buffer = []
            
        except KeyboardInterrupt:
            # Ctrl+C 清空当前缓冲区
            try:
                if sql_buffer:
                    print("\n已取消当前SQL输入")
                    sql_buffer = []
                else:
                    print("\n使用 'exit' 或 'quit' 退出")
            except KeyboardInterrupt:
                # 处理嵌套的 Ctrl+C，直接清空缓冲区并继续
                sql_buffer = []
            continue
        except EOFError:
            # 检查是否有未提交的事务
            check_and_handle_transaction(conn_manager)
            try:
                print("\n\n再见！")
            except KeyboardInterrupt:
                pass
            get_global_pool().close_all()
            break

        except Exception as e:
            print(f"错误: {e}")
            sql_buffer = []  # 出错时清空缓冲区
    
    # 断开连接并清理连接池
    conn_manager.close_connection()
    get_global_pool().close_all()


if __name__ == '__main__':
    main()
