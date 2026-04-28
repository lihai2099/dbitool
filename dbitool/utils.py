"""工具函数模块"""
from cryptography.fernet import Fernet
import os
from typing import Optional


class PasswordManager:
    """密码加密管理器"""
    KEY_FILE = os.path.expanduser('~/.dbitool_key')
    
    @classmethod
    def get_or_create_key(cls) -> bytes:
        """获取或创建加密密钥"""
        if os.path.exists(cls.KEY_FILE):
            with open(cls.KEY_FILE, 'rb') as f:
                return f.read()
        else:
            key = Fernet.generate_key()
            with open(cls.KEY_FILE, 'wb') as f:
                f.write(key)
            os.chmod(cls.KEY_FILE, 0o600)
            return key

    @classmethod
    def get_existing_key(cls) -> Optional[bytes]:
        """仅获取已存在的密钥，不存在则返回None"""
        if os.path.exists(cls.KEY_FILE):
            with open(cls.KEY_FILE, 'rb') as f:
                return f.read()
        return None
    
    @classmethod
    def encrypt(cls, password: str) -> str:
        """加密密码"""
        key = cls.get_or_create_key()
        f = Fernet(key)
        encrypted = f.encrypt(password.encode()).decode()
        return f"ENC:{encrypted}"
    
    @classmethod
    def decrypt_with_key(cls, encrypted: str, key: bytes) -> str:
        """使用指定密钥解密"""
        # 处理 ENC: 前缀
        if encrypted.startswith('ENC:'):
            encrypted = encrypted[4:]
        f = Fernet(key)
        return f.decrypt(encrypted.encode()).decode()

    @classmethod
    def decrypt(cls, encrypted: str) -> str:
        """解密密码"""
        try:
            key = cls.get_or_create_key()
            return cls.decrypt_with_key(encrypted, key)
        except Exception:
            # 如果解密失败，可能是明文密码，直接返回
            return encrypted

    @classmethod
    def is_likely_encrypted(cls, text: str) -> bool:
        """检查字符串是否看起来像加密过的"""
        if not text:
            return False
            
        if text.startswith('ENC:'):
            return True
        
        # 检查是否为 Fernet 格式 (Base64 编码，解码后首字节为 0x80)
        try:
            # 最小长度检查
            if len(text) < 20:
                return False
                
            import base64
            import binascii
            # 尝试解码
            try:
                header = base64.urlsafe_b64decode(text.encode())
                return len(header) > 0 and header[0] == 0x80
            except binascii.Error:
                return False
        except Exception:
            return False

    @classmethod
    def is_encrypted(cls, text: str) -> bool:
        """
        检查字符串是否已加密且能被当前密钥解密
        保留此方法用于向后兼容，但建议使用 is_likely_encrypted
        """
        try:
            # 处理 ENC: 前缀
            real_text = text
            if text.startswith('ENC:'):
                real_text = text[4:]

            key = cls.get_existing_key()
            if not key:
                return False

            f = Fernet(key)
            f.decrypt(real_text.encode())
            return True
        except Exception:
            return False


def check_and_handle_transaction(conn_manager) -> None:
    """
    检查并处理未提交的事务
    
    Args:
        conn_manager: ConnectionManager 实例
    """
    if conn_manager.is_connected():
        adapter = conn_manager.adapter
        if adapter and adapter.has_pending_transaction():
            try:
                choice = input("\n检测到有未提交的事务，是否提交？(Y/n): ").strip().lower()
                if choice == '' or choice == 'y':
                    adapter.commit()
                    print("已提交事务")
                else:
                    adapter.rollback()
                    print("已回滚事务")
            except (KeyboardInterrupt, EOFError):
                # 如果在输入时被中断，默认回滚
                print("\n操作取消，已回滚事务")
                try:
                    adapter.rollback()
                except Exception as e:
                    print(f"警告：回滚失败（连接可能已断开）: {e}")
            except Exception as e:
                # 如果提交/回滚失败（可能是连接已断开），清理事务标志
                print(f"\n警告：事务操作失败（连接可能已断开）: {e}")
                print("提示：如果连接已断开，无需提交/回滚")


def display_width(text: str) -> int:
    """计算字符串的显示宽度（中文字符按2个宽度）"""
    width = 0
    for char in text:
        if '\u4e00' <= char <= '\u9fff' or '\u3000' <= char <= '\u303f':
            width += 2
        else:
            width += 1
    return width


def pad_to_width(text: str, target_width: int) -> str:
    """按显示宽度填充字符串"""
    current_width = display_width(text)
    if current_width >= target_width:
        return text
    return text + ' ' * (target_width - current_width)
