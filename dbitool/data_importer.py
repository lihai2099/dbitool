"""数据导入模块 - 支持智能日期格式处理"""
import os
import re
from typing import List, Optional, Tuple, Any
from .connection_manager import ConnectionManager
from .settings_manager import SettingsManager


class DataImporter:
    """数据导入器 - 从文件导入数据到数据库表，支持智能日期处理"""
    
    # 日期格式正则表达式
    DATE_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}$')  # YYYY-MM-DD
    DATETIME_PATTERN = re.compile(r'^\d{4}-\d{2}-\d{2}\s+\d{2}:\d{2}:\d{2}$')  # YYYY-MM-DD HH:MM:SS
    
    def __init__(self, conn_manager: ConnectionManager, settings_manager: SettingsManager):
        """
        初始化数据导入器
        
        Args:
            conn_manager: 连接管理器
            settings_manager: 设置管理器
        """
        self.conn_manager = conn_manager
        self.settings_manager = settings_manager
    
    def import_data(self, filename: str, table_name: str, columns: Optional[List[str]] = None) -> None:
        """
        从文件导入数据到数据库表
        
        Args:
            filename: 数据文件名
            table_name: 目标表名
            columns: 要插入的列名列表，如果为None则插入所有列
        """
        try:
            # 处理文件路径
            if not os.path.isabs(filename):
                filename = os.path.abspath(filename)
            
            if not os.path.exists(filename):
                print(f"错误: 文件不存在: {filename}")
                return
            
            # 获取分隔符
            delimiter = self.settings_manager.get_delimiter()
            
            # 读取文件
            print(f"正在读取文件: {filename}")
            data_rows = self._read_from_file(filename, delimiter)
            
            if not data_rows:
                print("文件中没有数据")
                return
            
            # 验证列数
            expected_col_count = len(columns) if columns else len(data_rows[0])
            
            # 获取数据库类型
            db_type = self.conn_manager.adapter.db_type
            
            # 分析数据中的日期格式（仅对Oracle）
            date_columns = []
            if db_type == 'oracle' and data_rows:
                date_columns = self._detect_date_columns(data_rows[0])
                if date_columns:
                    print(f"提示: 检测到 {len(date_columns)} 个日期列，将使用 TO_DATE 函数转换")
            
            # 构造INSERT语句
            insert_sql = self._build_insert_sql(table_name, columns, expected_col_count, 
                                                db_type, date_columns)
            
            # 执行导入
            print(f"正在导入数据到表: {table_name}")
            success_count = 0
            error_count = 0
            error_details = []
            terminated_early = False
            
            for line_num, row_values in enumerate(data_rows, start=1):
                try:
                    # 验证列数
                    if len(row_values) != expected_col_count:
                        error_msg = f"第{line_num}行: 列数不匹配 (期望{expected_col_count}列，实际{len(row_values)}列)"
                        error_details.append(error_msg)
                        error_count += 1
                        
                        # 检查失败率
                        total_processed = success_count + error_count
                        if total_processed > 20:
                            failure_rate = error_count / total_processed
                            if failure_rate > 0.8:
                                print(f"\n警告: 失败率过高 ({failure_rate*100:.1f}%)，终止导入")
                                terminated_early = True
                                break
                        continue
                    
                    # 执行插入
                    self.conn_manager.adapter.execute(insert_sql, tuple(row_values))
                    success_count += 1
                    
                except Exception as e:
                    error_msg = f"第{line_num}行: {str(e)}"
                    error_details.append(error_msg)
                    error_count += 1
                    
                    # 检查失败率
                    total_processed = success_count + error_count
                    if total_processed > 20:
                        failure_rate = error_count / total_processed
                        if failure_rate > 0.8:
                            print(f"\n警告: 失败率过高 ({failure_rate*100:.1f}%)，终止导入")
                            terminated_early = True
                            break
            
            # 显示导入结果
            print(f"\n{'='*60}")
            if terminated_early:
                print(f"导入已终止（失败率过高）")
            else:
                print(f"导入完成")
            print(f"  文件: {filename}")
            print(f"  目标表: {table_name}")
            print(f"  成功: {success_count} 行")
            print(f"  失败: {error_count} 行")
            print(f"  分隔符: {delimiter}")
            if date_columns:
                print(f"  日期转换: 已对 {len(date_columns)} 个列使用 TO_DATE")
            
            # 显示错误详情（最多显示前10个）
            if error_details:
                print(f"\n错误详情:")
                for error in error_details[:10]:
                    print(f"  ✗ {error}")
                if len(error_details) > 10:
                    print(f"  ... 还有 {len(error_details) - 10} 个错误")
            
            print(f"{'='*60}")
            
        except Exception as e:
            print(f"导入失败: {e}")
    
    def _detect_date_columns(self, first_row: List[Any]) -> List[Tuple[int, str]]:
        """
        检测哪些列包含日期格式的数据
        
        Args:
            first_row: 第一行数据
            
        Returns:
            [(列索引, 日期格式), ...] 列表
        """
        date_columns = []
        
        for idx, value in enumerate(first_row):
            if value is None:
                continue
            
            value_str = str(value).strip()
            
            # 检测日期时间格式 YYYY-MM-DD HH:MM:SS
            if self.DATETIME_PATTERN.match(value_str):
                date_columns.append((idx, 'YYYY-MM-DD HH24:MI:SS'))
            # 检测日期格式 YYYY-MM-DD
            elif self.DATE_PATTERN.match(value_str):
                date_columns.append((idx, 'YYYY-MM-DD'))
        
        return date_columns
    
    def _build_insert_sql(self, table_name: str, columns: Optional[List[str]], 
                          col_count: int, db_type: str, 
                          date_columns: List[Tuple[int, str]]) -> str:
        """
        构建INSERT SQL语句，对Oracle的日期列使用TO_DATE
        
        Args:
            table_name: 表名
            columns: 列名列表
            col_count: 列数
            db_type: 数据库类型
            date_columns: 日期列信息 [(列索引, 日期格式), ...]
            
        Returns:
            SQL语句
        """
        # 构建列名部分
        if columns:
            columns_str = ', '.join(columns)
            insert_sql = f"INSERT INTO {table_name} ({columns_str}) VALUES "
        else:
            insert_sql = f"INSERT INTO {table_name} VALUES "
        
        # 构建VALUES部分
        if db_type == 'oracle' and date_columns:
            # Oracle: 对日期列使用TO_DATE，其他列使用占位符
            date_col_dict = {idx: fmt for idx, fmt in date_columns}
            value_parts = []
            
            for i in range(col_count):
                if i in date_col_dict:
                    # 日期列使用 TO_DATE(:n, 'format')
                    date_format = date_col_dict[i]
                    value_parts.append(f"TO_DATE(:{i+1}, '{date_format}')")
                else:
                    # 普通列使用占位符
                    value_parts.append(f":{i+1}")
            
            values_str = ', '.join(value_parts)
            insert_sql += f"({values_str})"
        else:
            # 其他数据库或没有日期列：使用普通占位符
            placeholders = self._get_placeholders(col_count)
            insert_sql += placeholders
        
        return insert_sql
    
    def _read_from_file(self, filename: str, delimiter: str) -> List[List[Any]]:
        """
        从文件读取数据
        
        Args:
            filename: 文件名
            delimiter: 分隔符
            
        Returns:
            数据行列表，每行是一个值列表
        """
        data_rows = []
        
        try:
            # 尝试使用UTF-8 with BOM编码读取
            with open(filename, 'r', encoding='utf-8-sig') as f:
                for line in f:
                    line = line.rstrip('\n\r')
                    if not line:
                        continue
                    
                    # 分割数据，移除末尾的空字符串（因为每行末尾有分隔符）
                    values = line.split(delimiter)
                    if values and values[-1] == '':
                        values = values[:-1]
                    
                    # 处理值
                    processed_values = []
                    for val in values:
                        # 去除值两端的空白字符
                        val = val.strip()
                        # 空字符串转换为None（数据库NULL）
                        if val == '':
                            processed_values.append(None)
                        else:
                            # 保持为字符串
                            processed_values.append(val)
                    
                    data_rows.append(processed_values)
            
            return data_rows
            
        except IOError as e:
            raise IOError(f"读取文件失败: {e}")
    
    def _get_placeholders(self, count: int) -> str:
        """
        根据数据库类型生成占位符
        
        Args:
            count: 占位符数量
            
        Returns:
            占位符字符串，例如 "(%s, %s, %s)"
        """
        db_type = self.conn_manager.adapter.db_type
        
        if db_type == 'oracle':
            # Oracle使用 :1, :2, :3 格式
            placeholders = ', '.join([f':{i+1}' for i in range(count)])
        elif db_type in ('mysql', 'postgresql', 'postgres'):
            # MySQL和PostgreSQL使用 %s 格式
            placeholders = ', '.join(['%s'] * count)
        else:
            # 默认使用 ? 格式
            placeholders = ', '.join(['?'] * count)
        
        return f"({placeholders})"
