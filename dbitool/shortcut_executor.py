"""快捷SQL执行器模块"""
from typing import List, Dict
from .connection_manager import ConnectionManager
from .result_formatter import ResultFormatter


class ShortcutExecutor:
    """快捷SQL执行器"""
    
    def __init__(self, shortcuts: List[Dict], conn_manager: ConnectionManager, formatter: ResultFormatter):
        self.shortcuts = shortcuts
        self.conn_manager = conn_manager
        self.formatter = formatter
        
        # 构建快捷键索引
        self.shortcut_map = {s['sqlkey'].lower(): s for s in shortcuts}
    
    def is_shortcut(self, command: str) -> bool:
        """判断是否为快捷SQL命令"""
        cmd_parts = command.strip().split(maxsplit=1)
        if not cmd_parts:
            return False
        return cmd_parts[0].lower() in self.shortcut_map
    
    def execute(self, command: str) -> bool:
        """执行快捷SQL"""
        cmd_parts = command.strip().split(maxsplit=1)
        if not cmd_parts:
            return False
        
        sqlkey = cmd_parts[0]
        lookup_key = sqlkey.lower()
        params_str = cmd_parts[1] if len(cmd_parts) > 1 else None
        show_sql = False
        
        # 去除参数值中可能的分号
        if params_str:
            params_str = params_str.strip().rstrip(';').strip()
            if params_str:
                # 允许在末尾追加 --sql 以打印SQL（如: tabspace --sql / tabspace user1 --sql）
                import re
                if re.search(r'\s+--sql\s*$', params_str, flags=re.IGNORECASE):
                    show_sql = True
                    params_str = re.sub(r'\s+--sql\s*$', '', params_str, flags=re.IGNORECASE).strip()
                elif params_str.lower() == '--sql':
                    show_sql = True
                    params_str = None
        
        if lookup_key not in self.shortcut_map:
            return False
        
        shortcut = self.shortcut_map[lookup_key]
        display_key = shortcut.get('sqlkey', sqlkey)
        
        # 阶段3：检测新格式（多参数）还是旧格式（单参数）
        # 注意：需要检查 parameters 的值是否真正有效（不为 None 或空列表），
        # 避免 "parameters": null 的配置被误判为多参数格式
        if shortcut.get('parameters'):
            return self._execute_multi_param(shortcut, params_str, display_key, show_sql=show_sql)
        else:
            return self._execute_single_param(shortcut, params_str, display_key, show_sql=show_sql)
    
    def _execute_single_param(self, shortcut: Dict, param_value: str, sqlkey: str, show_sql: bool = False) -> bool:
        """执行单参数快捷SQL（向后兼容）"""
        # 处理默认值
        if not param_value and 'default' in shortcut:
            param_value = str(shortcut['default'])
            
        # 阶段2：检查必需参数
        if shortcut.get('required') and not param_value:
            param_name = shortcut.get('parameter', '参数')
            print(f"\n错误: '{sqlkey}' 命令需要参数 <{param_name}>")
            print(f"用法: {sqlkey} <{param_name}>")
            if shortcut.get('describe'):
                print(f"说明: {shortcut['describe']}")
            return False
        
        try:
            # 构建SQL
            sql = shortcut['sql']
            
            # 如果有参数,添加条件
            if param_value and shortcut.get('parameter') and shortcut.get('condition'):
                condition = shortcut['condition']
                sql = self._build_sql_with_param(sql, condition, param_value)
            else:
                # 没有参数，移除{CONDITION}占位符
                if '{CONDITION}' in sql:
                    sql = sql.replace('{CONDITION}', '')
            
            return self._execute_sql(sql, show_sql=show_sql)
            
        except Exception as e:
            print(f"执行快捷SQL失败: {e}")
            return False

    def _execute_multi_param(self, shortcut: Dict, params_str: str, sqlkey: str, show_sql: bool = False) -> bool:
        """执行多参数快捷SQL"""
        param_configs = shortcut['parameters']
        
        # 解析参数
        if not params_str:
            param_values = {}
        elif '=' in params_str:
            # 命名参数格式: status=active created_after=2024-01-01
            param_values = self._parse_named_params(params_str)
        else:
            # 位置参数格式: active 2024-01-01
            param_values = self._parse_positional_params(params_str, param_configs)
        
        # 检查必需参数并填充默认值
        for param_config in param_configs:
            param_name = param_config['name']
            
            # 如果未提供参数，检查是否有默认值
            if param_name not in param_values:
                if 'default' in param_config:
                    param_values[param_name] = str(param_config['default'])
                elif param_config.get('required'):
                    print(f"\n错误: '{sqlkey}' 命令缺少必需参数 <{param_name}>")
                    param_usage = ' '.join([f"<{p['name']}>" for p in param_configs])
                    print(f"用法: {sqlkey} {param_usage}")
                    if shortcut.get('describe'):
                        print(f"说明: {shortcut['describe']}")
                    return False
        
        try:
            # 构建SQL
            sql = shortcut['sql']
            
            # 按顺序添加条件
            for param_config in param_configs:
                param_name = param_config['name']
                if param_name in param_values:
                    condition = param_config['condition']
                    param_value = param_values[param_name]
                    sql = self._build_sql_with_param(sql, condition, param_value)
            
            # 如果没有任何参数，移除{CONDITION}占位符
            if not param_values and '{CONDITION}' in sql:
                sql = sql.replace('{CONDITION}', '')
            
            return self._execute_sql(sql, show_sql=show_sql)
            
        except Exception as e:
            print(f"执行快捷SQL失败: {e}")
            return False

    def _parse_named_params(self, params_str: str) -> Dict[str, str]:
        """解析命名参数格式: key1=value1 key2=value2"""
        param_values = {}
        # 使用正则表达式匹配 key=value 对
        import re
        # 匹配 key=value，value可以包含空格（如果用引号包裹）
        pattern = r'(\w+)=([^\s]+|"[^"]*"|\'[^\']*\')'
        matches = re.findall(pattern, params_str)
        
        for key, value in matches:
            # 移除引号
            if (value.startswith('"') and value.endswith('"')) or \
               (value.startswith("'") and value.endswith("'")):
                value = value[1:-1]
            param_values[key] = value
        
        return param_values
    
    def _parse_positional_params(self, params_str: str, param_configs: List[Dict]) -> Dict[str, str]:
        """解析位置参数格式: value1 value2"""
        param_values = {}
        values = params_str.split()
        for i, param_config in enumerate(param_configs):
            if i < len(values):
                param_values[param_config['name']] = values[i]
        return param_values
    
    def _execute_sql(self, sql: str, show_sql: bool = False) -> bool:
        """执行SQL并显示结果"""
        # 移除末尾分号（与 SQLExecutor.execute_sql 保持一致，部分 adapter 不接受末尾分号）
        sql = sql.rstrip().rstrip(';').rstrip()
        if not sql:
            return True

        if show_sql:
            # 打印要执行的完整SQL
            print("\n" + "=" * 60)
            print("执行快捷SQL:")
            print("-" * 60)
            sql_lines = sql.strip().split('\n')
            for line in sql_lines:
                print(line)
            print("=" * 60)

        # 执行SQL
        columns, rows = self.conn_manager.adapter.execute(sql)
        
        # 显示结果
        if columns:
            self.formatter.display(columns, rows)
        else:
            print("执行成功")
        
        return True
    
    def _build_sql_with_param_safe(self, sql: str, condition: str, param_value: str) -> tuple:
        """
        阶段3：构建参数化SQL（安全版本）
        返回: (SQL语句, 参数元组)
        
        使用占位符代替直接拼接参数值，完全消除SQL注入风险
        """
        # 构建条件（不包含参数值，使用占位符）
        condition_stripped = condition.strip()
        condition_upper = condition_stripped.upper()
        
        # 使用 :1 作为占位符（Oracle风格）
        if 'LIKE' in condition_upper:
            full_condition = condition_stripped + " :1"
            param_actual = f"%{param_value}%"
        else:
            full_condition = condition_stripped + " :1"
            param_actual = param_value
        
        # 检查是否有{CONDITION}占位符
        if '{CONDITION}' in sql:
            result_sql = sql.replace('{CONDITION}', full_condition)
            return (result_sql, (param_actual,))
        
        # 智能检测插入位置
        sql_upper = sql.upper()
        has_where = 'WHERE' in sql_upper
        
        # 处理condition前缀
        if condition_upper.startswith('WHERE') and has_where:
            full_condition = ' AND ' + full_condition[6:] if full_condition.upper().startswith('WHERE') else full_condition
        elif condition_upper.startswith('AND') and not has_where:
            full_condition = ' WHERE ' + full_condition[4:] if full_condition.upper().startswith('AND') else full_condition
        elif not condition_upper.startswith('WHERE') and not condition_upper.startswith('AND'):
            if has_where:
                full_condition = ' AND ' + full_condition.lstrip()
            else:
                full_condition = ' WHERE ' + full_condition.lstrip()
        
        # 查找插入位置（简化版）
        trailing_keywords = ['ORDER BY', 'GROUP BY', 'HAVING', 'UNION', 'INTERSECT', 'MINUS', 'FETCH', 'OFFSET', 'FOR UPDATE']
        insert_pos = len(sql)
        
        for keyword in trailing_keywords:
            pos = sql_upper.rfind(keyword)
            if pos != -1 and pos < insert_pos:
                insert_pos = pos
        
        # 插入条件
        condition_sql = full_condition.lstrip()
        if insert_pos < len(sql):
            result_sql = sql[:insert_pos].rstrip() + ' ' + condition_sql + ' ' + sql[insert_pos:]
        else:
            result_sql = sql.rstrip() + ' ' + condition_sql
        
        return (result_sql, (param_actual,))
    
    def _build_sql_with_param(self, sql: str, condition: str, param_value: str) -> str:
        """
        智能构建带参数的SQL
        - 自动检测SQL中是否已有WHERE子句，智能添加WHERE或AND
        - 智能插入条件到ORDER BY/GROUP BY等子句之前
        - 转义单引号防止SQL错误
        - 括号平衡检查避免子查询误判
        - 支持{CONDITION}占位符显式指定插入位置
        - Oracle自动UPPER()实现大小写不敏感（仅对字符串参数）
        - 数字参数自动识别，不加引号和UPPER()
        """
        # 判断参数是否为纯数字（整数或浮点数），数字不加引号不做UPPER
        def _is_numeric(val: str) -> bool:
            try:
                float(val)
                return True
            except (ValueError, TypeError):
                return False

        is_numeric_param = _is_numeric(param_value)

        # 阶段1修复：转义单引号（数字不需要转义）
        param_value_escaped = param_value if is_numeric_param else param_value.replace("'", "''")
        
        # 构建完整的条件（带参数值）
        condition_stripped = condition.strip()
        condition_upper = condition_stripped.upper()
        
        # 检测是否为Oracle（通过adapter类型检测）
        is_oracle = False
        try:
            adapter_type = type(self.conn_manager.adapter).__name__
            is_oracle = 'Oracle' in adapter_type
        except:
            pass
        
        # 构建参数值部分
        if is_numeric_param:
            # 数字参数：直接裸用，不加引号，不加UPPER()
            param_part = param_value_escaped
        elif 'LIKE' in condition_upper:
            param_part = f"'%{param_value_escaped}%'"
        else:
            # Oracle字符串：使用UPPER()实现大小写不敏感
            if is_oracle:
                param_part = f"UPPER('{param_value_escaped}')"
            else:
                param_part = f"'{param_value_escaped}'"
        
        # 如果是Oracle且不是LIKE且不是数字参数，需要在列名上也加UPPER()
        if is_oracle and 'LIKE' not in condition_upper and not is_numeric_param:
            # 提取条件中的列名（支持表别名）
            # 例如: " WHERE d.tablespace_name=" -> "d.tablespace_name"
            import re
            match = re.search(r'([A-Za-z_][\w$#]*\.[A-Za-z_][\w$#]*|[A-Za-z_][\w$#]*)\s*[=<>]\s*$', condition_stripped)
            if match:
                column_expr = match.group(1)
                # 替换列名为UPPER(列名)
                start, end = match.span(1)
                condition_stripped = condition_stripped[:start] + f"UPPER({column_expr})" + condition_stripped[end:]
        
        full_condition = condition_stripped + param_part
        
        # 阶段2：检查是否有{CONDITION}占位符
        if '{CONDITION}' in sql:
            # 用户明确指定了插入位置，直接替换
            result = sql.replace('{CONDITION}', full_condition)
            return result
        
        # 没有占位符，使用智能检测
        # 检查SQL中是否已有WHERE子句（大小写不敏感）
        sql_upper = sql.upper()
        has_where = 'WHERE' in sql_upper
        
        # 处理condition，智能选择WHERE或AND
        # 如果condition以WHERE开头，但SQL已有WHERE，则替换为AND
        if condition_upper.startswith('WHERE') and has_where:
            full_condition = ' AND ' + full_condition[6:] if full_condition.upper().startswith('WHERE') else full_condition
        # 如果condition以AND开头，但SQL没有WHERE，则替换为WHERE
        elif condition_upper.startswith('AND') and not has_where:
            full_condition = ' WHERE ' + full_condition[4:] if full_condition.upper().startswith('AND') else full_condition
        elif not condition_upper.startswith('WHERE') and not condition_upper.startswith('AND'):
            # condition既不是WHERE也不是AND，根据SQL是否有WHERE添加前缀
            if has_where:
                full_condition = ' AND ' + full_condition.lstrip()
            else:
                full_condition = ' WHERE ' + full_condition.lstrip()
        
        # 查找需要在其之前插入条件的关键字（按优先级排序）
        trailing_keywords = [
            'ORDER BY',
            'GROUP BY', 
            'HAVING',
            'UNION',
            'INTERSECT',
            'MINUS',
            'FETCH',
            'OFFSET',
            'FOR UPDATE'
        ]
        
        # 阶段1修复：括号平衡检查
        # 从后往前扫描，只在最外层（括号深度为0）查找关键字
        insert_pos = len(sql)
        
        for keyword in trailing_keywords:
            # 从后往前扫描，跟踪括号深度
            paren_depth = 0
            idx = len(sql) - 1
            keyword_len = len(keyword)
            
            while idx >= keyword_len - 1:
                # 更新括号深度
                if sql[idx] == ')':
                    paren_depth += 1
                elif sql[idx] == '(':
                    paren_depth -= 1
                
                # 只在最外层（深度为0）检查关键字
                if paren_depth == 0:
                    # 检查当前位置是否匹配关键字
                    if idx >= keyword_len - 1:
                        potential_keyword = sql[idx - keyword_len + 1:idx + 1].upper()
                        if potential_keyword == keyword:
                            # 确保关键字前后是空白或边界
                            before_ok = (idx - keyword_len < 0) or sql[idx - keyword_len].isspace()
                            after_ok = (idx + 1 >= len(sql)) or sql[idx + 1].isspace()
                            
                            if before_ok and after_ok:
                                pos = idx - keyword_len + 1
                                if pos < insert_pos:
                                    insert_pos = pos
                                break
                
                idx -= 1
        
        # 在找到的位置之前插入条件
        condition_sql = full_condition.lstrip()
        if insert_pos < len(sql):
            # 在关键字之前插入，保留前后空格
            result = sql[:insert_pos].rstrip() + ' ' + condition_sql + ' ' + sql[insert_pos:]
        else:
            # 没有找到trailing关键字，直接追加
            result = sql.rstrip() + ' ' + condition_sql
        
        return result
    
    
    def show_shortcuts(self, sqlkey: str = "") -> None:
        """显示快捷SQL列表或指定快捷SQL详情"""
        if not self.shortcuts:
            print("未配置快捷SQL")
            return
        
        sqlkey = sqlkey.strip().rstrip(';').strip() if sqlkey else ""
        if sqlkey:
            shortcut = self.shortcut_map.get(sqlkey.lower())
            if not shortcut:
                print(f"未找到快捷SQL: {sqlkey}")
                return
            
            print(f"\n========== 快捷SQL: {shortcut['sqlkey']} ==========\n")
            print(f"快捷键: {shortcut['sqlkey']}")
            print(f"描述:   {shortcut.get('describe', '无描述')}")
            
            # 多参数格式
            if 'parameters' in shortcut:
                print("参数:")
                for param_config in shortcut['parameters']:
                    required_mark = " (必需)" if param_config.get('required') else " (可选)"
                    default_mark = f", 默认值: {param_config['default']}" if 'default' in param_config else ""
                    print(f"        {param_config['name']}{required_mark}{default_mark}")
            # 单参数格式
            elif shortcut.get('parameter'):
                required_mark = " (必需)" if shortcut.get('required') else " (可选)"
                default_mark = f", 默认值: {shortcut['default']}" if 'default' in shortcut else ""
                print(f"参数:   {shortcut['parameter']}{required_mark}{default_mark}")
            
            # 完整显示SQL，如果是多行则缩进显示
            sql_lines = shortcut['sql'].strip().split('\n')
            if len(sql_lines) == 1:
                print(f"SQL:    {sql_lines[0]}")
            else:
                print("SQL:")
                for line in sql_lines:
                    print(f"        {line}")
            print("-" * 60)
            return
        
        print("\n========== 已配置的快捷SQL ==========\n")
        
        # 1. 对快捷SQL按 sqlkey 排序
        sorted_shortcuts = sorted(self.shortcuts, key=lambda x: x.get('sqlkey', '').lower())
        
        # 2. 计算各列最大宽度
        # 第1列: "<sqlkey>" + padding
        # 第2列: "describe" + padding
        # 这里预留一定的固定宽度，或者根据当前数据动态计算
        from .utils import display_width, pad_to_width
        
        max_key_width = 0
        max_desc_width = 0
        
        for sc in sorted_shortcuts:
            k = f"<{sc.get('sqlkey', '')}>"
            d = sc.get('describe', '无描述')
            max_key_width = max(max_key_width, display_width(k))
            max_desc_width = max(max_desc_width, display_width(d))
            
        # 增加一些内边距
        key_pad = max_key_width + 2
        desc_pad = max_desc_width + 2
        
        # 为避免过宽，限制最大描述宽度
        if desc_pad > 40:
            desc_pad = 40
            
        # 计算每一整行的总宽度 (2组，每组包含 key 和 desc，外加边框和分隔符)
        # 表格格式: | <key> | desc || <key> | desc |
        # 我们用字符数精确计算，注意 '| ' 等固定字符的长度，以及 pad_to_width 使用的是显示宽度(display_width)
        # 实际打印时，len(pad_to_width(text, width)) 不一定等于 width（因为中文占2个宽度但只有一个字符）
        # 但是对于连字符 '-' 我们只能用 ASCII 字符对齐。
        # 这里用显示宽度来计算 '-' 的个数。
        # 结构: "| " (2) + cell1_k + " | " (3) + cell1_d + " || " (4) + cell2_k + " | " (3) + cell2_d + " |" (2)
        row_format_width = 2 + key_pad + 3 + desc_pad + 4 + key_pad + 3 + desc_pad + 2
        
        # 为了保证对齐，我们需要确保内容部分的显示宽度恰好等于 key_pad 和 desc_pad，
        # 所以外框的总宽度（包括两端的 | 字符）就是 row_format_width + 2 （如果是单独 |...| 的话）
        # 上面计算的 row_format_width 是整个字符串的显示宽度。我们要打出的 '-' 数量是内部宽度。
        # 内部宽度 = row_format_width - 2 (减去两边的 '|')
        inner_width = row_format_width - 2
        separator = "-" * inner_width
        
        # 3. 打印顶栏
        print(f"|{separator}|")
        
        # 4. 按行打印数据（每行2条记录）
        for i in range(0, len(sorted_shortcuts), 2):
            # 获取第一条记录
            sc1 = sorted_shortcuts[i]
            k1 = f"<{sc1.get('sqlkey', '')}>"
            d1 = sc1.get('describe', '无描述')
            # 截断过长的描述 TODO
                
            cell1_k = pad_to_width(k1, key_pad)
            cell1_d = pad_to_width(d1, desc_pad)
            
            # 获取第二条记录（可能没有）
            if i + 1 < len(sorted_shortcuts):
                sc2 = sorted_shortcuts[i + 1]
                k2 = f"<{sc2.get('sqlkey', '')}>"
                d2 = sc2.get('describe', '无描述')
                cell2_k = pad_to_width(k2, key_pad)
                cell2_d = pad_to_width(d2, desc_pad)
            else:
                cell2_k = pad_to_width("", key_pad)
                cell2_d = pad_to_width("", desc_pad)
                
            # 打印该行
            print(f"| {cell1_k} | {cell1_d} || {cell2_k} | {cell2_d} |")
            print(f"|{separator}|")
    
    def find_shortcuts(self, keyword: str) -> None:
        """搜索快捷SQL"""
        if not keyword:
            print("用法: findsql <关键字>")
            print("示例: findsql 表空间")
            return
        
        if not self.shortcuts:
            print("未配置快捷SQL")
            return
        
        # 搜索匹配的快捷SQL
        keyword_lower = keyword.lower()
        matches = []
        
        for shortcut in self.shortcuts:
            # 在快捷键、描述、SQL中搜索
            if (keyword_lower in (shortcut.get('sqlkey') or '').lower() or
                keyword_lower in (shortcut.get('describe') or '').lower() or
                keyword_lower in (shortcut.get('sql') or '').lower() or
                keyword_lower in (shortcut.get('parameter') or '').lower()):
                matches.append(shortcut)
        
        if not matches:
            print(f"未找到包含 '{keyword}' 的快捷SQL")
            return
        
        print(f"\n========== 搜索结果: '{keyword}' ==========\n")
        for shortcut in matches:
            print(f"快捷键: {shortcut['sqlkey']}")
            print(f"描述:   {shortcut.get('describe', '无描述')}")
            
            # 多参数格式
            if 'parameters' in shortcut:
                print("参数:")
                for param_config in shortcut['parameters']:
                    required_mark = " (必需)" if param_config.get('required') else " (可选)"
                    default_mark = f", 默认值: {param_config['default']}" if 'default' in param_config else ""
                    print(f"        {param_config['name']}{required_mark}{default_mark}")
            # 单参数格式
            elif shortcut.get('parameter'):
                required_mark = " (必需)" if shortcut.get('required') else " (可选)"
                default_mark = f", 默认值: {shortcut['default']}" if 'default' in shortcut else ""
                print(f"参数:   {shortcut['parameter']}{required_mark}{default_mark}")
            
            # 完整显示SQL，如果是多行则缩进显示
            sql_lines = shortcut['sql'].strip().split('\n')
            if len(sql_lines) == 1:
                print(f"SQL:    {sql_lines[0]}")
            else:
                print("SQL:")
                for line in sql_lines:
                    print(f"        {line}")
            print("-" * 60)
        
        print(f"\n找到 {len(matches)} 个匹配的快捷SQL")



