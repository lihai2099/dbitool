"""查询结果格式化显示模块"""
from typing import List, Tuple, Any, Optional


class ResultFormatter:
    """查询结果格式化显示"""
    
    COLUMN_THRESHOLD = 5  # 字段数阈值
    PAGE_SIZE = 20        # 分页大小
    
    def __init__(self):
        # 显示模式: 'auto' (自动), 'horizontal' (强制行显示), 'vertical' (强制列显示)
        self.display_mode = 'auto'
        self.output_file = None
        self.pagination_enabled = True
        self.silent = False

    def set_output_file(self, filepath: str) -> None:
        """设置输出文件"""
        self.output_file = filepath

    def set_pagination(self, enabled: bool) -> None:
        """设置是否分页"""
        self.pagination_enabled = enabled
    
    def set_silent(self, silent: bool) -> None:
        """设置是否静默模式"""
        self.silent = silent
    
    def _print(self, *args, **kwargs) -> None:
        """统一输出方法"""
        if self.output_file:
            sep = kwargs.get('sep', ' ')
            end = kwargs.get('end', '\n')
            text = sep.join(map(str, args)) + end
            try:
                with open(self.output_file, 'a', encoding='utf-8') as f:
                    f.write(text)
            except Exception as e:
                import sys
                sys.stderr.write(f"写入文件失败: {e}\n")
        else:
            print(*args, **kwargs)
    
    def set_display_mode(self, mode: str) -> bool:
        """设置显示模式"""
        if mode.lower() in ('auto', 'horizontal', 'vertical'):
            self.display_mode = mode.lower()
            return True
        return False
    
    def get_display_mode(self) -> str:
        """获取当前显示模式"""
        return self.display_mode
    
    def display(self, columns: List[str], rows: Any) -> None:
        """根据字段数量选择显示模式"""
        # 如果是列表，使用原有逻辑
        if isinstance(rows, list):
            if not rows:
                if not self.silent:
                    self._print("查询结果为空")
                return
            
            # 根据设置的显示模式决定如何显示
            if self.display_mode == 'horizontal':
                # 强制行显示
                self._display_horizontal(columns, rows)
            elif self.display_mode == 'vertical':
                # 强制列显示
                self._display_vertical(columns, rows)
            else:
                # 自动模式：根据表格宽度和终端宽度决定
                term_width = self._get_terminal_width()
                table_width = self._calculate_table_width(columns, rows)
                
                # 如果表格宽度超过终端宽度，或者字段数特别多（>10），则使用列显示
                if table_width > term_width or len(columns) > 10:
                    self._display_vertical(columns, rows)
                else:
                    self._display_horizontal(columns, rows)
        else:
            # 如果是迭代器/游标，使用流式显示
            self._display_iterator(columns, rows)

    def _get_terminal_width(self) -> int:
        """获取终端宽度"""
        import shutil
        try:
            return shutil.get_terminal_size().columns
        except:
            return 80  # 默认宽度

    def _calculate_table_width(self, columns: List[str], rows: List[Tuple]) -> int:
        """计算表格总宽度"""
        # 计算每列最大宽度
        col_widths = [len(str(col)) for col in columns]
        
        # 为了性能，只检查前100行
        sample_rows = rows[:100]
        
        for row in sample_rows:
            for i, val in enumerate(row):
                val_str = self._format_value(val)
                # 考虑包含中文字符的情况，简单处理：长度*1.5估算
                # 这里简单使用len，如果需要精确计算中文字宽需要额外库
                col_widths[i] = max(col_widths[i], len(val_str))
        
        # 总宽度 = 所有列宽 + 列间距(2空格) * (列数-1)
        total_width = sum(col_widths) + 2 * (len(columns) - 1)
        return total_width
    
    def _display_vertical(self, columns: List[str], rows: List[Tuple]) -> None:
        """列显示模式：每行显示一个字段"""
        max_col_width = max(len(str(col)) for col in columns)
        auto_scroll = False
        
        try:
            for i, row in enumerate(rows):
                if not self.silent:
                    self._print(f"\n{'='*20} 第 {i+1}/{len(rows)} 条记录 {'='*20}")
                for col, val in zip(columns, row):
                    # 字段名右对齐，值左对齐
                    self._print(f"{str(col).rjust(max_col_width)}: {self._format_value(val)}")
                
                # 只有在不是最后一条记录时才显示提示
                if i < len(rows) - 1:
                    if self.pagination_enabled and not self.output_file and not auto_scroll:
                        try:
                            choice = input("\n按回车键显示下一条，输入 all 显示全部 (输入 q 退出)... ").strip().lower()
                            if choice == 'q':
                                self._print("\n已取消显示")
                                break
                            if choice == 'all':
                                auto_scroll = True
                        except KeyboardInterrupt:
                            self._print("\n\n已取消显示")
                            break
        except KeyboardInterrupt:
            self._print("\n\n已取消显示")

    
    def _display_horizontal(self, columns: List[str], rows: List[Tuple]) -> None:
        """行显示模式：每行显示一条记录"""
        total_rows = len(rows)

        # 只有在启用分页、不是输出到文件、且数据超过20条时才询问
        if self.pagination_enabled and not self.output_file and total_rows > 20:
            try:
                choice = input(f"查询结果共 {total_rows} 行。全部显示请输入 all，否则按回车键分页显示: ").strip().lower()
                if choice == 'all':
                    # 用户选择全部显示，直接打印所有数据
                    self._print_table(columns, rows)
                else:
                    # 用户选择分页显示
                    self._paginate_display(columns, rows)
            except KeyboardInterrupt:
                self._print("\n\n已取消显示")
        else:
            # 数据量少于等于20条，或者禁用分页，或者输出到文件，直接全部显示
            self._print_table(columns, rows)

    
    def _paginate_display(self, columns: List[str], rows: List[Tuple]) -> None:
        """分页显示（列表模式）"""
        total = len(rows)
        start = 0
        auto_scroll = False

        try:
            while start < total:
                end = min(start + self.PAGE_SIZE, total)
                self._print_table(columns, rows[start:end])
                start = end

                if start < total:
                    if self.pagination_enabled and not self.output_file and not auto_scroll:
                        try:
                            choice = input(f"\n已显示 {start}/{total} 行，按回车键继续，输入 all 显示全部 (输入 q 退出)... ").strip().lower()
                            if choice == 'q':
                                self._print(f"\n已取消查看剩余记录（已显示 {start}/{total} 行）")
                                break
                            if choice == 'all':
                                auto_scroll = True
                        except KeyboardInterrupt:
                            self._print(f"\n\n已取消查看剩余记录（已显示 {start}/{total} 行）")
                            break
        except KeyboardInterrupt:
            self._print("\n\n已取消显示")

    def _fetch_batch(self, iterator: Any, size: int) -> List[Tuple]:
        """从迭代器获取一批数据"""
        batch = []
        try:
            # 如果是游标对象，通常有 fetchmany 方法
            if hasattr(iterator, 'fetchmany'):
                return iterator.fetchmany(size)

            # 否则作为普通迭代器处理
            for _ in range(size):
                try:
                    row = next(iterator)
                    batch.append(row)
                except StopIteration:
                    break
        except Exception:
            pass
        return batch

    def _close_iterator(self, iterator: Any) -> None:
        """尝试关闭游标/迭代器以释放资源"""
        try:
            close_method = getattr(iterator, 'close', None)
            if callable(close_method):
                close_method()
        except Exception:
            pass

    def _display_iterator(self, columns: List[str], iterator: Any) -> None:
        """流式显示（迭代器模式）- 根据显示模式选择"""
        try:
            # 根据设置的显示模式决定如何显示
            if self.display_mode == 'horizontal':
                # 强制行显示
                self._display_horizontal_stream(columns, iterator)
            elif self.display_mode == 'vertical':
                # 强制列显示
                self._display_vertical_stream(columns, iterator)
            else:
                # 自动模式：根据字段数量决定
                # 先获取第一批数据来判断
                first_batch = self._fetch_batch(iterator, 5)
                if not first_batch:
                    if not self.silent:
                        self._print("查询结果为空")
                    return

                # 判断显示模式
                term_width = self._get_terminal_width()
                table_width = self._calculate_table_width(columns, first_batch)

                # 如果表格宽度超过终端宽度，或者字段数特别多（>10），则使用列显示
                if table_width > term_width or len(columns) > 10:
                    self._display_vertical_stream(columns, iterator, first_batch)
                else:
                    self._display_horizontal_stream(columns, iterator, first_batch)
        finally:
            self._close_iterator(iterator)

    def _display_vertical_stream(self, columns: List[str], iterator: Any, first_batch: List[Tuple] = None) -> None:
        """列格式流式显示 - 逐条获取并显示
        
        Args:
            columns: 列名列表
            iterator: 数据迭代器/游标
            first_batch: 可选的第一批数据（用于自动模式判断后）
        """
        max_col_width = max(len(str(col)) for col in columns)
        auto_scroll = False
        record_count = 0

        try:
            # 如果有第一批数据，先显示它们
            if first_batch:
                for row in first_batch:
                    record_count += 1
                    if not self.silent:
                        self._print(f"\n{'='*20} 第 {record_count} 条记录 {'='*20}")
                    for col, val in zip(columns, row):
                        self._print(f"{str(col).rjust(max_col_width)}: {self._format_value(val)}")
                    # 检查是否还有更多数据（先尝试peek下一条）
                    # 为了避免额外的数据库查询，我们在显示后再检查
                    if self.pagination_enabled and not self.output_file and not auto_scroll:
                        # 先尝试获取下一条，如果有就提示，没有就不提示
                        next_batch = self._fetch_batch(iterator, 1)
                        if next_batch:
                            # 有下一条，显示提示并将数据放回处理
                            try:
                                choice = input("\n按回车键显示下一条，输入 all 显示全部 (输入 q 退出)... ").strip().lower()
                                if choice == 'q':
                                    self._print("\n已取消显示")
                                    return
                                if choice == 'all':
                                    auto_scroll = True
                            except KeyboardInterrupt:
                                self._print("\n\n已取消显示")
                                return
                            
                            # 显示这条数据
                            row = next_batch[0]
                            record_count += 1
                            if not self.silent:
                                self._print(f"\n{'='*20} 第 {record_count} 条记录 {'='*20}")
                            for col, val in zip(columns, row):
                                self._print(f"{str(col).rjust(max_col_width)}: {self._format_value(val)}")
                        # 如果没有下一条，循环会自然结束

            # 继续获取剩余数据
            while True:
                batch = self._fetch_batch(iterator, 1)
                if not batch:
                    break

                row = batch[0]  # fetchmany 返回列表
                record_count += 1

                if not self.silent:
                    self._print(f"\n{'='*20} 第 {record_count} 条记录 {'='*20}")
                for col, val in zip(columns, row):
                    self._print(f"{str(col).rjust(max_col_width)}: {self._format_value(val)}")

                # 交互控制 - 先peek下一条，如果有才显示提示
                if self.pagination_enabled and not self.output_file and not auto_scroll:
                    # 尝试获取下一条来判断是否还有更多数据
                    next_batch = self._fetch_batch(iterator, 1)
                    if next_batch:
                        # 有下一条，显示提示
                        try:
                            choice = input("\n按回车键显示下一条，输入 all 显示全部 (输入 q 退出)... ").strip().lower()
                            if choice == 'q':
                                self._print("\n已取消显示")
                                break
                            if choice == 'all':
                                auto_scroll = True
                        except KeyboardInterrupt:
                            self._print("\n\n已取消显示")
                            break
                        
                        # 显示peek到的这条数据
                        row = next_batch[0]
                        record_count += 1
                        if not self.silent:
                            self._print(f"\n{'='*20} 第 {record_count} 条记录 {'='*20}")
                        for col, val in zip(columns, row):
                            self._print(f"{str(col).rjust(max_col_width)}: {self._format_value(val)}")
                    # 如果没有下一条，循环会在下次迭代时结束
        except KeyboardInterrupt:
            self._print("\n\n已取消显示")

        if record_count > 0 and not self.silent:
            self._print(f"\n共显示 {record_count} 条记录")

    def _display_horizontal_stream(self, columns: List[str], iterator: Any, first_batch: List[Tuple] = None) -> None:
        """行格式流式显示
        
        Args:
            columns: 列名列表
            iterator: 数据迭代器/游标
            first_batch: 可选的第一批数据（用于自动模式判断后）
        """
        # 先收集前21条数据来判断是否需要询问（20条阈值）
        initial_rows = []
        if first_batch:
            initial_rows.extend(first_batch)
        
        # 继续获取直到21条或数据结束
        while len(initial_rows) < 21:
            batch = self._fetch_batch(iterator, 21 - len(initial_rows))
            if not batch:
                break
            initial_rows.extend(batch)
        
        total_rows = len(initial_rows)
        has_more = len(initial_rows) == 21  # 如果恰好21条，说明可能还有更多
        
        # 如果数据少于等于20条，直接全部显示
        if total_rows <= 20 and not has_more:
            # 计算列宽
            col_widths = [len(str(col)) for col in columns]
            for row in initial_rows:
                for i, val in enumerate(row):
                    val_str = self._format_value(val)
                    col_widths[i] = max(col_widths[i], len(val_str))
            
            # 打印表头
            header = "  ".join(str(col).ljust(col_widths[i]) for i, col in enumerate(columns))
            self._print(header)
            self._print("-" * len(header))
            
            # 打印所有数据
            for row in initial_rows:
                line = "  ".join(
                    self._format_value(val).ljust(col_widths[i])
                    for i, val in enumerate(row)
                )
                self._print(line)
            
            if total_rows > 0 and not self.silent:
                self._print(f"\n共显示 {total_rows} 行")
            return
        
        # 数据超过20条，先询问用户
        auto_scroll = False
        if self.pagination_enabled and not self.output_file:
            try:
                choice = input(f"查询结果超过 20 行。全部显示请输入 all，否则按回车键分页显示: ").strip().lower()
                if choice == 'all':
                    auto_scroll = True
            except KeyboardInterrupt:
                self._print("\n\n已取消显示")
                return
        
        # 计算列宽
        col_widths = [len(str(col)) for col in columns]
        for row in initial_rows:
            for i, val in enumerate(row):
                val_str = self._format_value(val)
                col_widths[i] = max(col_widths[i], len(val_str))
        
        # 打印表头
        header = "  ".join(str(col).ljust(col_widths[i]) for i, col in enumerate(columns))
        self._print(header)
        self._print("-" * len(header))
        
        record_count = 0
        
        # 打印初始收集的数据
        for row in initial_rows:
            line = "  ".join(
                self._format_value(val).ljust(col_widths[i])
                for i, val in enumerate(row)
            )
            self._print(line)
            record_count += 1
            
            # 每20条询问一次（如果不是自动滚动模式）
            if not auto_scroll and self.pagination_enabled and not self.output_file and record_count % 20 == 0:
                try:
                    choice = input(f"\n已显示 {record_count} 行，按回车键继续，输入 all 显示全部 (输入 q 退出)... ").strip().lower()
                    if choice == 'q':
                        self._print("\n已取消显示")
                        return
                    if choice == 'all':
                        auto_scroll = True
                except KeyboardInterrupt:
                    self._print(f"\n\n已取消查看剩余记录（已显示 {record_count} 行）")
                    return

        try:
            while True:
                # 分批获取数据
                batch = self._fetch_batch(iterator, self.PAGE_SIZE)
                if not batch:
                    break

                # 更新列宽
                for row in batch:
                    for i, val in enumerate(row):
                        val_str = self._format_value(val)
                        col_widths[i] = max(col_widths[i], len(val_str))

                # 打印数据
                for row in batch:
                    line = "  ".join(
                        self._format_value(val).ljust(col_widths[i])
                        for i, val in enumerate(row)
                    )
                    self._print(line)
                    record_count += 1

                # 交互控制
                if not auto_scroll and self.pagination_enabled and not self.output_file:
                    try:
                        choice = input(f"\n已显示 {record_count} 行，按回车键继续，输入 all 显示全部 (输入 q 退出)... ").strip().lower()
                        if choice == 'q':
                            self._print("\n已取消显示")
                            break
                        if choice == 'all':
                            auto_scroll = True
                    except KeyboardInterrupt:
                        self._print(f"\n\n已取消查看剩余记录（已显示 {record_count} 行）")
                        break
        except KeyboardInterrupt:
            self._print("\n\n已取消显示")

        if record_count > 0 and not self.silent:
            self._print(f"\n共显示 {record_count} 行")

    
    def _print_table(self, columns: List[str], rows: List[Tuple]) -> None:
        """打印表格"""
        # 计算每列宽度
        col_widths = [len(str(col)) for col in columns]
        for row in rows:
            for i, val in enumerate(row):
                val_str = self._format_value(val)
                col_widths[i] = max(col_widths[i], len(val_str))
        
        # 打印表头
        header = "  ".join(str(col).ljust(col_widths[i]) for i, col in enumerate(columns))
        self._print(header)
        self._print("-" * len(header))
        
        # 打印数据
        for row in rows:
            line = "  ".join(
                self._format_value(val).ljust(col_widths[i]) 
                for i, val in enumerate(row)
            )
            self._print(line)
    
    def _format_value(self, val) -> str:
        """格式化值"""
        if val is None:
            return "NULL"
        if isinstance(val, str):
            return f'"{val}"'
        return str(val)
    
    def display_ddl(self, ddl: str) -> None:
        """显示DDL语句"""
        if ddl:
            self._print("\n" + "="*60)
            self._print(ddl)
            self._print("="*60)
        else:
            self._print("未获取到DDL语句")
