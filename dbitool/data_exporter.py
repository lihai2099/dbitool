"""数据导出模块"""
import os
from typing import List, Tuple, Any
from .connection_manager import ConnectionManager
from .settings_manager import SettingsManager


class DataExporter:
    """数据导出器 - 将查询结果导出到文件"""
    
    def __init__(self, conn_manager: ConnectionManager, settings_manager: SettingsManager):
        """
        初始化数据导出器
        
        Args:
            conn_manager: 连接管理器
            settings_manager: 设置管理器
        """
        self.conn_manager = conn_manager
        self.settings_manager = settings_manager
    
    def export(self, filename: str, sql: str) -> None:
        """
        执行SQL查询并将结果导出到文件
        
        Args:
            filename: 导出的目标文件名
            sql: 要执行的SQL查询语句
        """
        try:
            # 处理文件路径
            if not os.path.isabs(filename):
                filename = os.path.abspath(filename)
            
            # 执行SQL查询
            print(f"正在执行查询...")
            sql = sql.rstrip().rstrip(';').rstrip()
            columns, rows = self.conn_manager.adapter.execute(sql)
            
            if not columns:
                print("查询没有返回结果集，无法导出")
                return
            
            # 获取分隔符
            delimiter = self.settings_manager.get_delimiter()
            
            # 如果rows是生成器，需要转换为列表以便计数
            if not isinstance(rows, list):
                rows = list(rows)
            
            # 写入文件
            print(f"正在导出到文件: {filename}")
            self._write_to_file(filename, columns, rows, delimiter)
            
            print(f"✓ 导出成功")
            print(f"  文件: {filename}")
            print(f"  列数: {len(columns)}")
            print(f"  行数: {len(rows)}")
            print(f"  分隔符: {delimiter}")
            
        except Exception as e:
            print(f"导出失败: {e}")
    
    def _write_to_file(self, filename: str, columns: List[str], 
                       rows: List[Tuple], delimiter: str) -> None:
        """
        将数据写入文件
        
        Args:
            filename: 文件名
            columns: 列名列表
            rows: 数据行列表
            delimiter: 分隔符
        """
        try:
            # 确保目录存在
            directory = os.path.dirname(filename)
            if directory and not os.path.exists(directory):
                os.makedirs(directory, exist_ok=True)
            
            # 使用UTF-8 with BOM编码，确保Excel等工具正确显示中文
            with open(filename, 'w', encoding='utf-8-sig', newline='') as f:
                # 写入列名行
                header_line = delimiter.join(columns) + delimiter + '\n'
                f.write(header_line)
                
                # 写入数据行
                for row in rows:
                    # 将每个值转换为字符串，None转换为空字符串
                    values = [self._format_value(val) for val in row]
                    data_line = delimiter.join(values) + delimiter + '\n'
                    f.write(data_line)
        
        except IOError as e:
            raise IOError(f"写入文件失败: {e}")
    
    def _format_value(self, value: Any) -> str:
        """
        格式化单个值为字符串
        
        Args:
            value: 要格式化的值
            
        Returns:
            格式化后的字符串
        """
        if value is None:
            return ''
        elif isinstance(value, str):
            # 字符串直接返回，不添加引号
            return value
        elif isinstance(value, (int, float)):
            # 数字转换为字符串
            return str(value)
        elif isinstance(value, bytes):
            # 字节类型尝试解码
            try:
                return value.decode('utf-8')
            except UnicodeDecodeError:
                return str(value)
        else:
            # 其他类型转换为字符串
            return str(value)
