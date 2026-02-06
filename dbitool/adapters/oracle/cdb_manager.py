"""Oracle CDB/PDB 管理模块"""
import oracledb
from typing import TYPE_CHECKING, Tuple, List

if TYPE_CHECKING:
    from .base_adapter import OracleBaseAdapter


class CDBManager:
    """
    Oracle CDB/PDB 管理器
    
    负责 CDB/PDB 多租户架构的管理
    """
    
    def __init__(self, adapter: 'OracleBaseAdapter'):
        """
        初始化 CDB 管理器
        
        Args:
            adapter: Oracle 基础适配器实例
        """
        self.adapter = adapter
    
    def get_current_container(self) -> str:
        """
        获取当前容器名
        
        Returns:
            容器名称
        """
        # 优先返回缓存的容器名
        if self.adapter._current_container:
            return self.adapter._current_container
        
        # 如果缓存为空，查询并缓存
        try:
            sql = "SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
            self.adapter.cursor.execute(sql)
            result = self.adapter.cursor.fetchone()
            self.adapter._current_container = result[0] if result else "UNKNOWN"
            return self.adapter._current_container
        except:
            return "UNKNOWN"
    
    def is_cdb(self) -> bool:
        """
        检测是否为 CDB 架构
        
        Returns:
            是否为 CDB
        """
        try:
            sql = "SELECT CDB FROM V$DATABASE"
            self.adapter.cursor.execute(sql)
            result = self.adapter.cursor.fetchone()
            return result and result[0] == 'YES'
        except:
            return False
    
    def list_pdbs(self) -> Tuple[List[str], List[Tuple]]:
        """
        列出所有 PDB
        
        Returns:
            (列名列表, 数据行列表)
        """
        sql = """
            SELECT con_id, name, open_mode, restricted,
                   CASE 
                       WHEN open_mode = 'READ WRITE' AND restricted = 'NO' THEN '✓ 可切换'
                       WHEN open_mode = 'READ ONLY' AND restricted = 'NO' THEN '✓ 可切换(只读)'
                       WHEN open_mode = 'MOUNTED' THEN '✗ 未打开'
                       WHEN restricted = 'YES' THEN '⚠ 受限模式'
                       ELSE open_mode
                   END AS status
            FROM v$pdbs 
            ORDER BY con_id
        """
        return self.adapter.execute(sql)
    
    def switch_container(self, container_name: str) -> bool:
        """
        切换容器
        
        Args:
            container_name: 目标容器名称
        
        Returns:
            是否切换成功
        """
        try:
            # 检查容器是否存在以及其状态
            check_sql = """
                SELECT con_id, name, open_mode, restricted
                FROM v$containers 
                WHERE UPPER(name) = UPPER(:1)
            """
            self.adapter.cursor.execute(check_sql, (container_name,))
            result = self.adapter.cursor.fetchone()
            
            if not result:
                print(f"错误: 容器 '{container_name}' 不存在")
                print("提示: 使用 'showpdbs' 命令查看所有可用的容器")
                return False
            
            con_id, container_actual_name, open_mode, restricted = result
            container_actual_name = container_actual_name.strip()
            
            # 检查容器是否已打开
            if open_mode == 'MOUNTED':
                print(f"错误: 容器 '{container_actual_name}' 当前状态为 MOUNTED，无法切换")
                if container_actual_name != 'CDB$ROOT':
                    print(f"提示: 请先在CDB中执行 'ALTER PLUGGABLE DATABASE {container_actual_name} OPEN' 打开PDB")
                return False
            
            # 警告受限模式
            if restricted == 'YES':
                print(f"警告: 容器 '{container_actual_name}' 处于受限模式 (RESTRICTED)")
            
            # 使用重新连接的方式切换容器
            return self._reconnect_to_container(container_actual_name)
            
        except Exception as e:
            print(f"切换容器失败: {e}")
            # 尝试恢复原始连接
            self._restore_original_connection()
            return False
    
    def go_back_to_root(self) -> bool:
        """
        切换回 CDB$ROOT（使用原始配置连接）
        
        Returns:
            是否切换成功
        """
        try:
            print(f"正在切换回原始连接 (CDB$ROOT)...")
            return self._restore_original_connection()
        except Exception as e:
            print(f"切换回CDB失败: {e}")
            return False
    
    def _reconnect_to_container(self, container_name: str) -> bool:
        """
        重新连接到指定容器
        
        Args:
            container_name: 容器名称
        
        Returns:
            是否成功
        """
        # 关闭当前连接
        if self.adapter.cursor:
            self.adapter.cursor.close()
        if self.adapter.connection:
            self.adapter.connection.close()
        
        # 构建新的 service_name
        if container_name == 'CDB$ROOT':
            new_service_name = self.adapter.config['service_name']
        else:
            # PDB 的 service_name 通常是 PDB 名称的小写形式
            new_service_name = container_name.lower()
        
        # 重新连接
        dsn = oracledb.makedsn(
            host=self.adapter.config['host'],
            port=self.adapter.config['port'],
            service_name=new_service_name
        )
        
        # 处理特权连接模式
        mode = oracledb.AUTH_MODE_DEFAULT
        if self.adapter.config.get('sys_mode') == 'sysdba':
            mode = oracledb.AUTH_MODE_SYSDBA
        elif self.adapter.config.get('sys_mode') == 'sysoper':
            mode = oracledb.AUTH_MODE_SYSOPER
        
        # 获取连接超时时间
        connect_timeout = self.adapter.config.get('connect_timeout', 15)
        
        self.adapter.connection = oracledb.connect(
            user=self.adapter.config['username'],
            password=self.adapter.config['password'],
            dsn=dsn,
            mode=mode,
            tcp_connect_timeout=connect_timeout
        )
        self.adapter.cursor = self.adapter.connection.cursor()
        
        # 更新缓存的容器名
        self.adapter._current_container = container_name
        
        print(f"✓ 已切换到容器: {container_name}")
        return True
    
    def _restore_original_connection(self) -> bool:
        """
        恢复到原始连接
        
        Returns:
            是否成功
        """
        # 关闭当前连接
        if self.adapter.cursor:
            self.adapter.cursor.close()
        if self.adapter.connection:
            self.adapter.connection.close()
        
        # 使用原始配置重新连接
        dsn = oracledb.makedsn(
            host=self.adapter.config['host'],
            port=self.adapter.config['port'],
            service_name=self.adapter.config['service_name']
        )
        
        mode = oracledb.AUTH_MODE_DEFAULT
        if self.adapter.config.get('sys_mode') == 'sysdba':
            mode = oracledb.AUTH_MODE_SYSDBA
        elif self.adapter.config.get('sys_mode') == 'sysoper':
            mode = oracledb.AUTH_MODE_SYSOPER
        
        connect_timeout = self.adapter.config.get('connect_timeout', 15)
        
        self.adapter.connection = oracledb.connect(
            user=self.adapter.config['username'],
            password=self.adapter.config['password'],
            dsn=dsn,
            mode=mode,
            tcp_connect_timeout=connect_timeout
        )
        self.adapter.cursor = self.adapter.connection.cursor()
        
        # 更新缓存的容器名
        try:
            sql = "SELECT SYS_CONTEXT('USERENV', 'CON_NAME') FROM DUAL"
            self.adapter.cursor.execute(sql)
            result = self.adapter.cursor.fetchone()
            self.adapter._current_container = result[0] if result else "UNKNOWN"
        except:
            self.adapter._current_container = "UNKNOWN"
        
        print(f"✓ 已切换回: {self.adapter._current_container}")
        return True
