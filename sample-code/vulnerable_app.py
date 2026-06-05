"""
示例漏洞代码 — 用于测试代码审查系统。

此文件故意包含多种安全漏洞和代码质量问题，
用于验证四Agent流水线的检测能力。
"""

import os
import pickle
import subprocess

# SEC002: 硬编码密钥
API_KEY = "sk-live-abc123456789xyz"
DB_PASSWORD = "admin12345"

# SEC003: 不安全的eval
SECRET_TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"


def process_user_input(user_input):
    """处理用户输入 — 包含命令注入风险。"""
    # SEC004: 命令注入
    result = os.system(f"echo {user_input}")
    return result


def query_database(user_id):
    """查询数据库 — 包含SQL注入风险。"""
    # SEC001: SQL注入
    query = "SELECT * FROM users WHERE id = %s" % user_id
    cursor.execute(query)
    return cursor.fetchall()


def load_user_data(data):
    """加载用户数据 — 包含不安全反序列化。"""
    # SEC005: 不安全的反序列化
    return pickle.loads(data)


def hash_password(password):
    """哈希密码 — 使用弱哈希算法。"""
    import hashlib
    # SEC006: 弱加密
    return hashlib.md5(password.encode()).hexdigest()


def read_file(filename):
    """读取文件 — 包含路径遍历风险。"""
    # SEC007: 路径遍历（通过正则检测）
    with open("/data/" + filename, "r") as f:
        return f.read()


def risky_function(items=[]):
    """使用可变默认参数 — 逻辑bug。"""
    # QUAL002: 可变默认参数
    items.append(1)
    return items


def catch_all():
    """捕获所有异常。"""
    try:
        risky_operation()
    except:  # QUAL001: 裸异常捕获
        pass


def debug_mode():
    """Debug模式。"""
    # QUAL003: Debug模式
    debug = True
    app.run(debug=True)


def calculate(a, b):
    # QUAL004: TODO标记
    # TODO: 添加参数校验
    print(a + b)  # QUAL005: print调试输出
    return a + b


# 主入口
if __name__ == "__main__":
    print("Running vulnerable app...")
    process_user_input("test")
