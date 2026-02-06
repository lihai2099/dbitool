"""SQL执行器模块"""
import os
from .connection_manager import ConnectionManager
from .result_formatter import ResultFormatter


class SQLExecutor:
    """SQL执行器"""
    
    def __init__(self, conn_manager: ConnectionManager, formatter: ResultFormatter, silent: bool = False):
        self.conn_manager = conn_manager
        self.formatter = formatter
        self.silent = silent
    
    def execute_sql(self, sql: str) -> None:
        """执行普通SQL语句"""
        try:
            # 去除末尾的分号（Oracle和MySQL的execute方法不需要分号）
            sql = sql.rstrip().rstrip(';').rstrip()
            
            if not sql:
                return
            
            columns, rows = self.conn_manager.adapter.execute(sql)
            
            if columns:
                self.formatter.display(columns, rows)
            else:
                if not self.silent:
                    print("执行成功")
                
        except Exception as e:
            print(f"执行SQL失败: {e}")
    
    def execute_file(self, filepath: str) -> None:
        """执行SQL文件"""
        # 处理路径
        if not os.path.isabs(filepath):
            # 相对路径，转换为绝对路径
            filepath = os.path.abspath(filepath)
        
        if not os.path.exists(filepath):
            print(f"文件不存在: {filepath}")
            return
        
        try:
            with open(filepath, 'r', encoding='utf-8') as f:
                script = f.read()
            
            if not self.silent:
                print(f"正在执行文件: {filepath}")
                print("-" * 60)
            
            # 解析SQL语句
            statements = self._parse_sql_script(script)
            
            if not statements:
                if not self.silent:
                    print("文件中没有有效的SQL语句")
                return

            db_type = self.conn_manager.get_db_type().lower()
            persistent_vars = {} if db_type == 'oracle' else None
            
            # 逐条执行SQL语句
            success_count = 0
            error_count = 0
            
            for i, statement in enumerate(statements, 1):
                try:
                    if db_type == 'oracle':
                        try:
                            statement = self._substitute_oracle_vars(statement, persistent_vars)
                        except (KeyboardInterrupt, EOFError):
                            print("\n已取消执行")
                            return
                        if not statement.strip():
                            continue

                    # 显示正在执行的语句（截取前50个字符）
                    if not self.silent:
                        preview = statement.replace('\n', ' ')[:50]
                        print(f"\n[{i}/{len(statements)}] 执行: {preview}{'...' if len(statement) > 50 else ''}")
                    
                    # 执行SQL
                    columns, rows = self.conn_manager.adapter.execute(statement)
                    
                    # 显示结果
                    if columns:
                        self.formatter.display(columns, rows)
                        if not self.silent:
                            if isinstance(rows, list):
                                print(f"返回 {len(rows)} 行记录")
                            else:
                                print("✓ 查询完成")
                    else:
                        if not self.silent:
                            print("✓ 执行成功")
                    
                    success_count += 1
                    
                except Exception as e:
                    print(f"✗ 执行失败: {e}")
                    error_count += 1
            
            if not self.silent:
                print("-" * 60)
                print(f"文件执行完成: 成功 {success_count} 条, 失败 {error_count} 条")
            
        except Exception as e:
            print(f"执行文件失败: {e}")

    def _substitute_oracle_vars(self, statement: str, persistent_vars: dict) -> str:
        """
        Oracle SQL*Plus风格变量替换
        - &var: 每条语句内提示一次
        - &&var: 整个文件执行过程中只提示一次
        """
        if not statement:
            return statement

        statement_vars = {}
        result = []
        i = 0
        length = len(statement)

        while i < length:
            ch = statement[i]
            if ch != '&':
                result.append(ch)
                i += 1
                continue

            # 处理单&或双&&
            is_double = (i + 1 < length and statement[i + 1] == '&')
            start = i + 2 if is_double else i + 1

            # 变量名必须以字母或下划线开头
            if start < length and (statement[start].isalpha() or statement[start] == '_'):
                j = start + 1
                while j < length and (statement[j].isalnum() or statement[j] == '_'):
                    j += 1

                var_name = statement[start:j]
                if is_double:
                    if var_name in persistent_vars:
                        value = persistent_vars[var_name]
                    else:
                        value = input(f"请输入变量 {var_name} 的值: ")
                        persistent_vars[var_name] = value
                else:
                    if var_name in statement_vars:
                        value = statement_vars[var_name]
                    else:
                        value = input(f"请输入变量 {var_name} 的值: ")
                        statement_vars[var_name] = value

                result.append(value)
                i = j
                continue

            # 非合法变量名，原样输出
            if is_double:
                result.append('&&')
                i += 2
            else:
                result.append('&')
                i += 1

        return ''.join(result)

    def _parse_sql_script(self, script: str) -> list:
        """解析SQL脚本为语句列表（支持Oracle块与复杂结构）"""
        db_type = self.conn_manager.get_db_type().lower()
        is_oracle = db_type == 'oracle'
        statements = []
        buffer = []
        tokens = []
        current_token = ''
        has_sql_content = False

        in_single_quote = False
        in_double_quote = False
        in_line_comment = False
        in_block_comment = False
        in_q_quote = False
        q_quote_end = ''
        in_plsql_block = False

        matching_delims = {
            '[': ']',
            '{': '}',
            '(': ')',
            '<': '>'
        }

        def flush_token() -> None:
            nonlocal current_token, tokens, in_plsql_block
            if current_token:
                tokens.append(current_token.upper())
                current_token = ''
                if is_oracle and not in_plsql_block and self._is_oracle_plsql_start(tokens):
                    in_plsql_block = True

        def end_statement(strip_semicolon: bool) -> None:
            nonlocal buffer, tokens, current_token, in_plsql_block, has_sql_content
            flush_token()
            stmt = ''.join(buffer).strip()
            if stmt and has_sql_content:
                if strip_semicolon:
                    while stmt.endswith(';'):
                        stmt = stmt[:-1].rstrip()
                if stmt:
                    statements.append(stmt)
            buffer = []
            tokens = []
            current_token = ''
            in_plsql_block = False
            has_sql_content = False

        for line in script.splitlines(True):
            # Oracle: 使用单独一行 "/" 作为PL/SQL块终结符
            if is_oracle and in_plsql_block and not in_single_quote and not in_double_quote \
               and not in_q_quote and not in_block_comment:
                if line.strip() == '/':
                    end_statement(False)
                    in_line_comment = False
                    continue

            i = 0
            while i < len(line):
                ch = line[i]
                next_ch = line[i + 1] if i + 1 < len(line) else ''

                if in_line_comment:
                    buffer.append(ch)
                    if ch == '\n':
                        in_line_comment = False
                    i += 1
                    continue

                if in_block_comment:
                    buffer.append(ch)
                    if ch == '*' and next_ch == '/':
                        buffer.append(next_ch)
                        i += 2
                        in_block_comment = False
                    else:
                        i += 1
                    continue

                if in_q_quote:
                    buffer.append(ch)
                    if ch == q_quote_end and next_ch == "'":
                        buffer.append(next_ch)
                        i += 2
                        in_q_quote = False
                    else:
                        i += 1
                    continue

                if in_single_quote:
                    buffer.append(ch)
                    if ch == "'" and next_ch == "'":
                        buffer.append(next_ch)
                        i += 2
                        continue
                    if ch == "'":
                        in_single_quote = False
                    i += 1
                    continue

                if in_double_quote:
                    buffer.append(ch)
                    if ch == '"' and next_ch == '"':
                        buffer.append(next_ch)
                        i += 2
                        continue
                    if ch == '"':
                        in_double_quote = False
                    i += 1
                    continue

                # 非注释/非引号模式
                if ch == '-' and next_ch == '-':
                    flush_token()
                    in_line_comment = True
                    buffer.append(ch)
                    buffer.append(next_ch)
                    i += 2
                    continue

                if ch == '/' and next_ch == '*':
                    flush_token()
                    in_block_comment = True
                    buffer.append(ch)
                    buffer.append(next_ch)
                    i += 2
                    continue

                if is_oracle and (ch == 'q' or ch == 'Q') and next_ch == "'":
                    if i + 2 < len(line):
                        flush_token()
                        delim = line[i + 2]
                        q_quote_end = matching_delims.get(delim, delim)
                        in_q_quote = True
                        buffer.append(ch)
                        buffer.append(next_ch)
                        buffer.append(delim)
                        i += 3
                        continue

                if ch == "'":
                    flush_token()
                    in_single_quote = True
                    buffer.append(ch)
                    has_sql_content = True
                    i += 1
                    continue

                if ch == '"':
                    flush_token()
                    in_double_quote = True
                    buffer.append(ch)
                    has_sql_content = True
                    i += 1
                    continue

                if is_oracle and not in_plsql_block:
                    if ch.isalnum() or ch == '_':
                        current_token += ch
                    else:
                        flush_token()

                buffer.append(ch)
                if not ch.isspace():
                    has_sql_content = True

                if ch == ';' and not in_plsql_block:
                    end_statement(True)

                i += 1

        if buffer:
            end_statement(not in_plsql_block)

        return statements

    def _is_oracle_plsql_start(self, tokens: list) -> bool:
        """判断Oracle语句是否为PL/SQL块或可替换对象定义"""
        if not tokens:
            return False

        first = tokens[0]
        if first in ('DECLARE', 'BEGIN'):
            return True

        if first != 'CREATE':
            return False

        idx = 1
        if len(tokens) <= idx:
            return False

        if tokens[idx] == 'OR':
            if len(tokens) <= idx + 1 or tokens[idx + 1] != 'REPLACE':
                return False
            idx += 2

        if len(tokens) <= idx:
            return False

        if tokens[idx] in ('EDITIONABLE', 'NONEDITIONABLE'):
            idx += 1

        if len(tokens) <= idx:
            return False

        obj_type = tokens[idx]
        if obj_type in ('PROCEDURE', 'FUNCTION', 'PACKAGE', 'TRIGGER', 'TYPE'):
            return True

        if obj_type == 'PACKAGE' and idx + 1 < len(tokens) and tokens[idx + 1] == 'BODY':
            return True

        if obj_type == 'TYPE' and idx + 1 < len(tokens) and tokens[idx + 1] == 'BODY':
            return True

        return False
