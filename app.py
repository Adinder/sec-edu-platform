import os
from datetime import datetime, timezone, timedelta
import re
import random
import string

# 东八区时区
CST = timezone(timedelta(hours=8))

def now_cst():
    """返回当前北京时间"""
    return datetime.now(CST).replace(tzinfo=None)

def generate_captcha(length=4):
    """生成随机验证码（大写字母 + 数字）"""
    chars = string.ascii_uppercase + string.digits
    return ''.join(random.choice(chars) for _ in range(length))

import requests
from dotenv import load_dotenv
from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    flash,
    session,
    send_from_directory,
)
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Text,
    DateTime,
    Boolean,
    ForeignKey,
    case
)
from sqlalchemy.orm import declarative_base, relationship, sessionmaker, scoped_session


BASE_DIR = os.path.abspath(os.path.dirname(__file__))
# 加载 .env 中的环境变量
load_dotenv(os.path.join(BASE_DIR, ".env"))
UPLOAD_FOLDER = os.path.join(BASE_DIR, "uploads")
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

DATABASE_URL = "sqlite:///" + os.path.join(BASE_DIR, "data.db")

# DeepSeek API 配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_API_URL = os.getenv(
    "DEEPSEEK_API_URL",
    "https://api.deepseek.com/v1/chat/completions",
)

engine = create_engine(DATABASE_URL, echo=False, future=True)
SessionLocal = scoped_session(sessionmaker(bind=engine, autoflush=False, autocommit=False))
Base = declarative_base()


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="student")  # student / teacher / admin
    name = Column(String(50))
    status = Column(String(20), default="active")  # active / disabled

    progresses = relationship("LearningProgress", back_populates="user")

    def verify_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class KnowledgeUnit(Base):
    __tablename__ = "knowledge_units"

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    content = Column(Text, nullable=False)
    module = Column(String(100), nullable=False, default="基础知识")
    order = Column(Integer, default=0)

    progresses = relationship("LearningProgress", back_populates="knowledge")


class LearningProgress(Base):
    __tablename__ = "learning_progress"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    knowledge_id = Column(Integer, ForeignKey("knowledge_units.id"), nullable=False)
    completed = Column(Boolean, default=False)
    completed_at = Column(DateTime)

    user = relationship("User", back_populates="progresses")
    knowledge = relationship("KnowledgeUnit", back_populates="progresses")


class Resource(Base):
    __tablename__ = "resources"

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    file_path = Column(String(255), nullable=False)
    file_type = Column(String(50))
    uploader_id = Column(Integer, ForeignKey("users.id"))
    upload_time = Column(DateTime, default=now_cst)
    download_count = Column(Integer, default=0)

    uploader = relationship("User")


class Exam(Base):
    __tablename__ = "exams"

    id = Column(Integer, primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text)
    created_at = Column(DateTime, default=now_cst)

    questions = relationship("ExamQuestion", back_populates="exam")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True)
    stem = Column(Text, nullable=False)
    options_text = Column(Text, nullable=False)  # 使用 '||' 分隔选项
    correct_option = Column(String(10), nullable=False)  # 如 "A"
    explanation = Column(Text)

    exam_links = relationship("ExamQuestion", back_populates="question")


class ExamQuestion(Base):
    __tablename__ = "exam_questions"

    id = Column(Integer, primary_key=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    order = Column(Integer, default=0)

    exam = relationship("Exam", back_populates="questions")
    question = relationship("Question", back_populates="exam_links")


class ExamAttempt(Base):
    __tablename__ = "exam_attempts"

    id = Column(Integer, primary_key=True)
    exam_id = Column(Integer, ForeignKey("exams.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    score = Column(Integer, default=0)
    submitted_at = Column(DateTime, default=now_cst)


class ExamAnswer(Base):
    __tablename__ = "exam_answers"

    id = Column(Integer, primary_key=True)
    attempt_id = Column(Integer, ForeignKey("exam_attempts.id"), nullable=False)
    question_id = Column(Integer, ForeignKey("questions.id"), nullable=False)
    user_option = Column(String(10))
    is_correct = Column(Boolean, default=False)


class Message(Base):
    __tablename__ = "messages"

    id         = Column(Integer, primary_key=True)
    user_id    = Column(Integer, ForeignKey("users.id"), nullable=False)
    content    = Column(Text, nullable=False)
    created_at = Column(DateTime, default=now_cst)
    parent_id  = Column(Integer, ForeignKey("messages.id"), nullable=True)

    author  = relationship("User")
    replies = relationship(
        "Message",
        backref=__import__("sqlalchemy.orm", fromlist=["backref"]).backref(
            "parent", remote_side="Message.id"
        ),
        order_by="Message.created_at",
    )


def init_db():
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 初始化部分知识点
        if db.query(KnowledgeUnit).count() == 0:
            units = [
                KnowledgeUnit(
                    title="信息安全基本概念与CIA三要素",
                    content=(
                        "【学习目标】\n"
                        "理解信息安全的基本概念和 CIA 三要素，为后续学习打下基础。\n\n"
                        "【核心概念】\n"
                        "1. 信息安全：保护信息及其相关系统不受未授权访问、使用、披露、破坏、篡改或丢失。\n"
                        "2. CIA 三要素：\n"
                        "   - 机密性（Confidentiality）：只有被授权的人或系统才能访问信息，例如加密、访问控制。\n"
                        "   - 完整性（Integrity）：信息在存储和传输过程中保持准确、一致，未被未授权修改，例如数字签名、校验和。\n"
                        "   - 可用性（Availability）：在需要时，授权用户能够访问和使用信息和系统，例如容灾备份、高可用架构。\n\n"
                        "【常见误区】\n"
                        "- 只关注机密性而忽略可用性，例如系统经常宕机也是安全问题。\n"
                        "- 认为“安全=安装杀毒软件”，忽略了账号、权限、配置等更关键因素。"
                    ),
                    module="信息安全基础",
                    order=1,
                ),
                KnowledgeUnit(
                    title="常见安全威胁与攻击分类",
                    content=(
                        "【学习目标】\n"
                        "了解常见的安全威胁类型，形成整体安全风险意识。\n\n"
                        "【攻击按来源分类】\n"
                        "1. 外部攻击：来自互联网的黑客、自动化攻击脚本、恶意软件等。\n"
                        "2. 内部威胁：内部人员误操作、恶意泄露数据、弱密码共享账号等。\n\n"
                        "【攻击按意图分类】\n"
                        "1. 窃取数据：如数据库泄露、钓鱼邮件窃取账号。\n"
                        "2. 破坏服务：如 DDoS 导致网站瘫痪。\n"
                        "3. 篡改内容：如篡改网页、伪造业务记录。\n\n"
                        "【典型安全事件】\n"
                        "- 大规模数据泄露（密码、身份证号、手机号）\n"
                        "- 勒索软件加密整台电脑/服务器，要求支付赎金\n"
                        "思考：你身边有哪些场景可能已暴露在这些威胁之下？"
                    ),
                    module="信息安全基础",
                    order=2,
                ),
                KnowledgeUnit(
                    title="密码与账号安全：弱口令与社工",
                    content=(
                        "【学习目标】\n"
                        "理解弱密码和社会工程学的危害，学会设计和管理安全密码。\n\n"
                        "【密码相关风险】\n"
                        "1. 弱口令：如 123456、password、姓名+生日等，极易被暴力破解或字典攻击命中。\n"
                        "2. 账号共享：多人共用同一账号，无法追责，且一旦泄露影响范围极大。\n"
                        "3. 多处复用同一密码：一处泄露，处处“沦陷”。\n\n"
                        "【社会工程学常见手法】\n"
                        "1. 假冒 IT 人员要求提供验证码或密码。\n"
                        "2. 钓鱼链接：伪造登录页面骗取账号密码。\n"
                        "3. 利用人情、权威、好奇心等心理弱点。\n\n"
                        "【安全建议】\n"
                        "- 使用长度 ≥ 12 且包含大小写字母、数字和符号的复杂密码。\n"
                        "- 不同重要网站使用不同密码，可借助密码管理器管理。\n"
                        "- 不转发验证码、不口头报出密码，不在不明网站输入账号。"
                    ),
                    module="身份与访问控制",
                    order=3,
                ),
                KnowledgeUnit(
                    title="Web 安全：XSS（跨站脚本）",
                    content=(
                        "【学习目标】\n"
                        "理解 XSS 攻击的原理与防护思路。\n\n"
                        "【XSS 原理】\n"
                        "攻击者将恶意脚本代码（通常是 JavaScript）注入到网页中，当其他用户访问该页面时，浏览器会执行这些恶意脚本，导致：\n"
                        "- 窃取 Cookie 或本地存储中的敏感信息；\n"
                        "- 伪造用户操作（发帖、转账等）；\n"
                        "- 篡改页面内容，引导访问恶意网站。\n\n"
                        "【常见类型】\n"
                        "1. 反射型 XSS：恶意脚本存在于 URL 参数中，服务端直接回显。\n"
                        "2. 存储型 XSS：恶意脚本存入数据库，在多次访问时被展示给所有用户。\n"
                        "3. DOM 型 XSS：前端 JS 在处理 DOM 时拼接了不可信数据导致执行。\n\n"
                        "【防护措施】\n"
                        "- 对输出到 HTML 的内容进行转义（如使用模板引擎默认的自动转义）。\n"
                        "- 严格区分数据与代码，避免在 innerHTML 中直接拼接未过滤的用户输入。\n"
                        "- 合理使用 CSP（Content Security Policy）限制脚本来源。"
                    ),
                    module="常见攻击与防护",
                    order=4,
                ),
                KnowledgeUnit(
                    title="Web 安全：SQL 注入",
                    content=(
                        "【学习目标】\n"
                        "了解 SQL 注入攻击原理，并掌握基本防护方法。\n\n"
                        "【攻击原理】\n"
                        "应用程序将用户输入直接拼接到 SQL 语句中执行，攻击者可以通过构造特殊输入破坏原有语义，例如：\n"
                        "登录查询：SELECT * FROM users WHERE username = 'admin' AND password = '123456';\n"
                        "如果未做过滤，攻击者输入密码：' OR 1=1 --\n"
                        "拼接后可能变成：\n"
                        "SELECT * FROM users WHERE username = 'admin' AND password = '' OR 1=1 --';\n"
                        "从而绕过密码验证。\n\n"
                        "【危害】\n"
                        "- 未授权读取、修改、删除数据库数据；\n"
                        "- 获取管理员账号，甚至执行系统命令。\n\n"
                        "【防护措施】\n"
                        "- 使用预编译语句/参数化查询（Prepared Statement），避免字符串拼接 SQL；\n"
                        "- 对输入进行长度和格式校验，只接受预期格式（如纯数字 ID）；\n"
                        "- 数据库账号最小权限原则，避免 Web 应用账号拥有超高权限。"
                    ),
                    module="常见攻击与防护",
                    order=5,
                ),
                KnowledgeUnit(
                    title="Web 安全：CSRF（跨站请求伪造）",
                    content=(
                        "【学习目标】\n"
                        "理解 CSRF 攻击的基本流程和防御手段。\n\n"
                        "【攻击思路】\n"
                        "1. 受害者已登录某网站 A，并保持会话（Cookie 仍有效）。\n"
                        "2. 攻击者引诱受害者访问恶意页面 B。\n"
                        "3. 页面 B 静默向 A 发起敏感请求（如转账、修改邮箱），浏览器会自动携带 A 的 Cookie，\n"
                        "   如果 A 未做防护，就会误以为是受害者本人操作。\n\n"
                        "【典型场景】\n"
                        "- 伪造转账请求；\n"
                        "- 修改绑定邮箱或密码；\n"
                        "- 发帖、评论刷广告。\n\n"
                        "【防护措施】\n"
                        "- 对关键操作使用 CSRF Token，并在服务端校验；\n"
                        "- 对敏感操作使用二次确认（如输入密码/短信验证码）；\n"
                        "- 合理设置 Cookie 的 SameSite 属性，限制跨站携带。"
                    ),
                    module="常见攻击与防护",
                    order=6,
                ),
                KnowledgeUnit(
                    title="基础密码学：对称加密与非对称加密",
                    content=(
                        "【学习目标】\n"
                        "了解最常用的两类加密方式及其典型应用场景。\n\n"
                        "【对称加密】\n"
                        "- 加密和解密使用同一个密钥，如 AES、SM4；\n"
                        "- 优点：速度快，适合大量数据加密（如磁盘、数据库字段）；\n"
                        "- 缺点：密钥分发困难，密钥泄露风险大。\n\n"
                        "【非对称加密】\n"
                        "- 使用一对密钥：公钥负责加密/验证签名，私钥负责解密/生成签名，如 RSA、ECC；\n"
                        "- 适合用于密钥交换、数字签名和身份认证。\n\n"
                        "【典型应用】\n"
                        "- HTTPS：使用非对称加密协商对称密钥，再用对称加密传输业务数据；\n"
                        "- 代码签名、软件签名：通过私钥签名、公钥验证，防止被篡改。"
                    ),
                    module="密码与加密",
                    order=7,
                ),
                KnowledgeUnit(
                    title="哈希函数与密码存储",
                    content=(
                        "【学习目标】\n"
                        "理解哈希函数的基本性质，知道密码不能明文存储。\n\n"
                        "【哈希函数】\n"
                        "- 将任意长度输入映射为固定长度输出（摘要）；\n"
                        "- 具有单向性、抗碰撞性等安全特性；\n"
                        "- 常见算法：SHA-256、SM3 等。\n\n"
                        "【密码存储原则】\n"
                        "- 绝不在数据库中明文存储密码；\n"
                        "- 使用专门的密码哈希算法（如 bcrypt、Argon2 等），并加盐；\n"
                        "- 避免使用简单的 MD5/sha1 直接对密码做一次哈希。\n\n"
                        "【攻击方式】\n"
                        "- 暴力破解：尝试所有可能组合；\n"
                        "- 字典攻击/彩虹表攻击：利用预计算的哈希表快速反查；\n"
                        "通过加盐和慢哈希算法可以大幅提高攻击成本。"
                    ),
                    module="密码与加密",
                    order=8,
                ),
                KnowledgeUnit(
                    title="日志与审计：安全事件追踪",
                    content=(
                        "【学习目标】\n"
                        "了解日志在安全中的作用，知道哪些关键操作需要记录。\n\n"
                        "【为什么要记日志】\n"
                        "- 事后追踪：发生安全事件后，追溯攻击路径和影响范围；\n"
                        "- 合规要求：部分法律法规要求对操作留痕；\n"
                        "- 日常运维：发现异常行为和性能瓶颈。\n\n"
                        "【关键日志内容示例】\n"
                        "- 登录/登出（成功、失败原因、IP、UA）；\n"
                        "- 重要数据的新增、修改、删除；\n"
                        "- 权限变更（角色调整、授权/回收权限）；\n"
                        "- 文件上传/下载、导出数据等敏感操作。\n\n"
                        "【注意事项】\n"
                        "- 日志中避免直接记录明文密码、完整身份证号等敏感信息；\n"
                        "- 合理设置日志留存时间和访问权限；\n"
                        "- 对日志本身也要防篡改，例如集中存储、定期备份。"
                    ),
                    module="安全管理与合规",
                    order=9,
                ),
                KnowledgeUnit(
                    title="个人安全实践清单",
                    content=(
                        "【学习目标】\n"
                        "将前面章节的知识落到个人日常行为中，形成可执行的安全习惯。\n\n"
                        "【账号与密码】\n"
                        "- 为重要账号开启两步验证（2FA）；\n"
                        "- 定期检查并更新重要账号密码；\n"
                        "- 不在公共电脑上登录重要账号。\n\n"
                        "【网络与设备】\n"
                        "- 不随意连接未知 Wi-Fi，敏感操作尽量使用可信网络；\n"
                        "- 手机和电脑设置锁屏密码，启用自动锁屏；\n"
                        "- 定期更新系统和应用补丁，关闭不必要服务和端口。\n\n"
                        "【数据与隐私】\n"
                        "- 不在公开场合拍摄和传播包含敏感信息的屏幕/文件；\n"
                        "- 重要数据定期备份到安全位置；\n"
                        "- 谨慎填写各类“抽奖”“测试”类表单，避免过度暴露个人隐私。\n\n"
                        "可以对照以上清单，给自己做一次小体检，看看还有哪些可以改进的地方。"
                    ),
                    module="个人安全实践",
                    order=10,
                ),
            ]
            db.add_all(units)

        # 初始化一个示例在线测试
        if db.query(Exam).count() == 0:
            exam = Exam(
                title="信息安全基础章节测验",
                description="针对基础知识章节的简短测验，用于自查学习效果。",
            )
            db.add(exam)
            db.flush()

            q1 = Question(
                stem="信息安全中的 CIA 三要素不包括以下哪个选项？",
                options_text="A. 机密性||B. 完整性||C. 可用性||D. 可靠性",
                correct_option="D",
                explanation="CIA 分别是机密性（Confidentiality）、完整性（Integrity）、可用性（Availability），可靠性通常不作为三要素之一单独提出。",
            )
            q2 = Question(
                stem="以下哪种做法最容易导致密码被暴力破解或字典攻击成功？",
                options_text="A. 使用长度 16 且包含多种字符的随机密码||B. 为每个网站设置不同密码||C. 使用 123456 作为多个网站的通用密码||D. 使用密码管理器保存复杂密码",
                correct_option="C",
                explanation="短且简单、重复使用的弱口令是最容易被攻击者利用的。",
            )
            q3 = Question(
                stem="防止 SQL 注入最根本有效的措施是：",
                options_text="A. 只在内网部署应用||B. 使用预编译语句/参数化查询||C. 把错误信息隐藏起来||D. 使用复杂的数据库密码",
                correct_option="B",
                explanation="预编译语句会将 SQL 结构与参数分离，从根本上避免通过拼接字符串篡改语句结构。",
            )
            db.add_all([q1, q2, q3])
            db.flush()

            links = [
                ExamQuestion(exam_id=exam.id, question_id=q1.id, order=1),
                ExamQuestion(exam_id=exam.id, question_id=q2.id, order=2),
                ExamQuestion(exam_id=exam.id, question_id=q3.id, order=3),
            ]
            db.add_all(links)

        db.commit()
    finally:
        db.close()


def create_app():
    app = Flask(__name__)
    app.config["SECRET_KEY"] = os.getenv("SECRET_KEY", "dev-secret-key-change-me")
    app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

    @app.teardown_appcontext
    def remove_session(exception=None):
        SessionLocal.remove()

    # ----------------- 辅助函数与装饰器 -----------------

    def get_db():
        return SessionLocal()

    def current_user():
        uid = session.get("user_id")
        if not uid:
            return None
        db = get_db()
        return db.get(User, uid)

    def login_required(view):
        from functools import wraps

        @wraps(view)
        def wrapped(*args, **kwargs):
            if not session.get("user_id"):
                flash("请先登录。", "warning")
                return redirect(url_for("login", next=request.path))
            return view(*args, **kwargs)

        return wrapped

    def role_required(*roles):
        from functools import wraps

        def decorator(view):
            @wraps(view)
            def wrapped(*args, **kwargs):
                user = current_user()
                if not user or user.role not in roles:
                    flash("无权访问该功能。", "danger")
                    return redirect(url_for("index"))
                return view(*args, **kwargs)

            return wrapped

        return decorator

    @app.context_processor
    def inject_user():
        return {"current_user": current_user()}

    # ----------------- 路由：认证 -----------------

    CAPTCHA_CODE = "123"       # 固定验证码
    LOGIN_MAX_FAIL = 5         # 最大失败次数
    LOGIN_LOCKOUT_SEC = 300    # 锁定时长（秒）

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            captcha_code = generate_captcha(4)
            session['captcha_code'] = captcha_code
            return render_template("login.html", captcha_code=captcha_code)

        # POST
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        user_input_captcha = request.form.get("captcha", "").strip().upper()

        # 验证码验证
        if not session.get('captcha_code') or user_input_captcha != session.get('captcha_code'):
            flash("验证码错误，请重新输入。", "danger")
            session['captcha_code'] = generate_captcha(4)
            return render_template("login.html", captcha_code=session['captcha_code'])

        db = get_db()
        user = db.query(User).filter_by(username=username).first()

        fail_key = f"login_fail_{username}"
        lock_key = f"login_lock_{username}"

        # 仅对真实存在的用户检查锁定
        locked_until = session.get(lock_key)
        if locked_until and user:
            remaining = locked_until - datetime.now(CST).timestamp()
            if remaining > 0:
                flash(f"登录失败次数过多，请 {int(remaining)} 秒后再试。", "danger")
                return render_template("login.html", captcha_code=session.get('captcha_code'))
            else:
                session.pop(lock_key, None)
                session.pop(fail_key, None)

        if not user or not user.verify_password(password):
            if user:  # 只对真实用户进行失败计数
                fail_count = session.get(fail_key, 0) + 1
                session[fail_key] = fail_count
                if fail_count >= LOGIN_MAX_FAIL:
                    session[lock_key] = datetime.now(CST).timestamp() + LOGIN_LOCKOUT_SEC
                    flash(f"失败次数过多，账号已被锁定 {LOGIN_LOCKOUT_SEC // 60} 分钟。", "danger")
                else:
                    flash(f"用户名或密码错误，还剩 {LOGIN_MAX_FAIL - fail_count} 次机会。", "danger")
            else:
                flash("用户名或密码错误。", "danger")

            session['captcha_code'] = generate_captcha(4)
            return render_template("login.html", captcha_code=session['captcha_code'])

        if user.status != "active":
            flash("账户已被禁用，请联系管理员。", "danger")
            return render_template("login.html", captcha_code=session.get('captcha_code'))

        # 登录成功
        session.pop(fail_key, None)
        session.pop(lock_key, None)
        session["user_id"] = user.id
        session["role"] = user.role
        flash("登录成功。", "success")

        from urllib.parse import urlparse
        next_url = request.args.get("next") or ""
        if not next_url or urlparse(next_url).netloc:
            next_url = url_for("index")

        return redirect(next_url)

        return render_template("login.html")

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            name = request.form.get("name", "").strip()
            password = request.form.get("password", "").strip()
            confirm = request.form.get("confirm", "").strip()

            if not username or not password:
                flash("用户名和密码不能为空。", "warning")
                return render_template("register.html")
            if password != confirm:
                flash("两次输入的密码不一致。", "warning")
                return render_template("register.html")
            # 长度至少8位
            if len(password) < 8:
                flash("密码长度不能少于 8 位。", "warning")
                return render_template("register.html")

            # 必须包含大写字母
            if not re.search(r'[A-Z]', password):
                flash("密码必须包含至少一个大写字母。", "warning")
                return render_template("register.html")

            # 必须包含小写字母
            if not re.search(r'[a-z]', password):
                flash("密码必须包含至少一个小写字母。", "warning")
                return render_template("register.html")

            # 必须包含数字
            if not re.search(r'\d', password):
                flash("密码必须包含至少一个数字。", "warning")
                return render_template("register.html")

            # 必须包含特殊字符
            if not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
                flash("密码必须包含至少一个特殊字符，如 !@#$%。", "warning")
                return render_template("register.html")

            db = get_db()
            if db.query(User).filter_by(username=username).first():
                flash("该用户名已被注册，请更换一个。", "danger")
                return render_template("register.html")

            # 首个注册用户为管理员，其余为学生
            user_count = db.query(User).count()
            role = "admin" if user_count == 0 else "student"

            user = User(
                username=username,
                name=name or username,
                role=role,
                password_hash=generate_password_hash(password),
            )
            db.add(user)
            db.commit()
            if role == "admin":
                flash("注册成功，当前系统首个用户，已自动授予管理员权限。", "success")
            else:
                flash("注册成功，请使用新账号登录。", "success")
            return redirect(url_for("login"))

        return render_template("register.html")

    @app.route("/logout")
    def logout():
        session.clear()
        flash("已退出登录。", "info")
        return redirect(url_for("index"))

    # ----------------- 路由：主页与知识介绍 -----------------

    @app.route("/")
    def index():
        db = get_db()
        total_units = db.query(KnowledgeUnit).count()
        progress_percent = 0
        if current_user() and total_units:
            completed = (
                db.query(LearningProgress)
                .filter_by(user_id=current_user().id, completed=True)
                .count()
            )
            progress_percent = int(completed * 100 / total_units)

        return render_template(
            "index.html",
            progress_percent=progress_percent,
            total_units=total_units,
        )

    @app.route("/knowledge")
    @login_required
    def knowledge():
        db = get_db()
        units = db.query(KnowledgeUnit).order_by(KnowledgeUnit.order).all()
        progresses = {}
        if current_user():
            for p in (
                db.query(LearningProgress)
                .filter_by(user_id=current_user().id, completed=True)
                .all()
            ):
                progresses[p.knowledge_id] = True
        return render_template("knowledge.html", units=units, progresses=progresses)

    @app.post("/knowledge/<int:unit_id>/complete")
    @login_required
    def complete_knowledge(unit_id):
        db = get_db()
        user = current_user()
        progress = (
            db.query(LearningProgress)
            .filter_by(user_id=user.id, knowledge_id=unit_id)
            .first()
        )
        if not progress:
            progress = LearningProgress(
                user_id=user.id,
                knowledge_id=unit_id,
                completed=True,
                completed_at=now_cst(),
            )
            db.add(progress)
        else:
            progress.completed = True
            progress.completed_at = now_cst()
        db.commit()
        flash("学习进度已更新。", "success")
        return redirect(url_for("knowledge"))

    # ----------------- 路由：学习进度 -----------------

    @app.route("/progress")
    @login_required
    def progress():
        db = get_db()
        user = current_user()
        total_units = db.query(KnowledgeUnit).count()
        completed = (
            db.query(LearningProgress)
            .filter_by(user_id=user.id, completed=True)
            .count()
        )
        percent = int(completed * 100 / total_units) if total_units else 0
        return render_template(
            "progress.html",
            total_units=total_units,
            completed=completed,
            percent=percent,
        )

    # ----------------- 路由：资源上传与下载 -----------------

    ALLOWED_EXTENSIONS = {
        "pdf", "doc", "docx", "ppt", "pptx", "xls", "xlsx",
        "txt", "md", "png", "jpg", "jpeg", "gif", "zip", "rar",
    }

    @app.route("/resources", methods=["GET", "POST"])
    @login_required
    def resources():
        import uuid
        db = get_db()
        user = current_user()
        if request.method == "POST":
            if user.role not in ("teacher", "admin"):
                flash("只有教师或管理员可以上传资料。", "danger")
                return redirect(url_for("resources"))

            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()
            file = request.files.get("file")

            if not title or not file:
                flash("标题和文件不能为空。", "warning")
                return redirect(url_for("resources"))

            filename = secure_filename(file.filename)
            if not filename:
                flash("文件名不合法。", "warning")
                return redirect(url_for("resources"))

            ext = os.path.splitext(filename)[1].lstrip(".").lower()
            if ext not in ALLOWED_EXTENSIONS:
                flash(f"不支持上传「.{ext}」类型的文件。", "warning")
                return redirect(url_for("resources"))

            # 加 UUID 前缀防止同名文件覆盖
            unique_filename = f"{uuid.uuid4().hex}_{filename}"
            save_path = os.path.join(app.config["UPLOAD_FOLDER"], unique_filename)
            file.save(save_path)

            res = Resource(
                title=title,
                description=description,
                file_path=unique_filename,
                file_type=ext,
                uploader_id=user.id,
            )
            db.add(res)
            db.commit()
            flash("文件上传成功。", "success")
            return redirect(url_for("resources"))

        resources_list = db.query(Resource).order_by(Resource.upload_time.desc()).all()
        return render_template("resources.html", resources=resources_list)

    @app.route("/resources/<int:res_id>/download")
    @login_required
    def download_resource(res_id):
        db = get_db()
        res = db.get(Resource, res_id)
        if not res:
            flash("资源不存在。", "danger")
            return redirect(url_for("resources"))

        res.download_count = (res.download_count or 0) + 1
        db.commit()
        return send_from_directory(
            app.config["UPLOAD_FOLDER"], res.file_path, as_attachment=True
        )

    # 可直接在浏览器预览的扩展名
    PREVIEWABLE_EXTS = {
        "pdf",
        "png", "jpg", "jpeg", "gif", "webp", "svg", "bmp", "ico",
        "txt", "md", "csv", "log",
        "mp4", "webm", "ogg",
        "mp3", "wav",
    }

    @app.route("/resources/<int:res_id>/preview")
    @login_required
    def preview_resource(res_id):
        db = get_db()
        res = db.get(Resource, res_id)
        if not res:
            flash("资源不存在。", "danger")
            return redirect(url_for("resources"))

        ext = os.path.splitext(res.file_path)[1].lstrip(".").lower()
        if ext not in PREVIEWABLE_EXTS:
            flash(
                f"「.{ext}」格式暂不支持在线预览，请下载后用本地程序打开。",
                "warning",
            )
            return redirect(url_for("resources"))

        return send_from_directory(app.config["UPLOAD_FOLDER"], res.file_path)

    @app.post("/resources/<int:res_id>/delete")
    @login_required
    @role_required("teacher", "admin")
    def delete_resource(res_id):
        db = get_db()
        res = db.get(Resource, res_id)
        if not res:
            flash("资源不存在。", "danger")
            return redirect(url_for("resources"))

        file_path = os.path.join(app.config["UPLOAD_FOLDER"], res.file_path)
        if os.path.exists(file_path):
            try:
                os.remove(file_path)
            except OSError:
                pass

        db.delete(res)
        db.commit()
        flash("资源已删除。", "info")
        return redirect(url_for("resources"))

    # ----------------- 路由：在线测试 -----------------

    @app.route("/exams")
    @login_required
    def exams():
        db = get_db()
        user = current_user()
        exam_list = db.query(Exam).order_by(Exam.created_at.desc()).all()

        # 查询当前用户完成的试卷 id 集合
        completed_exam_ids = set(
            row.exam_id
            for row in db.query(ExamAttempt.exam_id)
            .filter_by(user_id=user.id)
            .all()
        )

        return render_template(
            "exams.html",
            exams=exam_list,
            completed_exam_ids=completed_exam_ids,
        )

    @app.route("/exams/<int:exam_id>", methods=["GET", "POST"])
    @login_required
    def take_exam(exam_id):
        db = get_db()
        exam = db.get(Exam, exam_id)
        if not exam:
            flash("试卷不存在。", "danger")
            return redirect(url_for("exams"))

        links = (
            db.query(ExamQuestion)
            .filter_by(exam_id=exam.id)
            .order_by(ExamQuestion.order)
            .all()
        )
        questions = [l.question for l in links]

        if request.method == "POST":
            user = current_user()
            total = len(questions)
            score = 0
            attempt = ExamAttempt(exam_id=exam.id, user_id=user.id, score=0)
            db.add(attempt)
            db.flush()

            answers_detail = []
            for q in questions:
                field_name = f"q_{q.id}"
                user_opt = request.form.get(field_name)
                is_correct = user_opt == q.correct_option
                if is_correct:
                    score += 1
                ans = ExamAnswer(
                    attempt_id=attempt.id,
                    question_id=q.id,
                    user_option=user_opt,
                    is_correct=is_correct,
                )
                db.add(ans)
                answers_detail.append((q, user_opt, is_correct))

            attempt.score = score
            db.commit()

            return render_template(
                "exam_result.html",
                exam=exam,
                total=total,
                score=score,
                answers=answers_detail,
            )

        # GET：已完成则跳转解析页
        user = current_user()
        existing_attempt = (
            db.query(ExamAttempt)
            .filter_by(exam_id=exam.id, user_id=user.id)
            .order_by(ExamAttempt.submitted_at.desc())
            .first()
        )
        if existing_attempt:
            flash("你已完成该试卷，以下为本次作答解析。", "info")
            return redirect(url_for("review_exam", exam_id=exam.id))

        # 展示试题
        processed = []
        for q in questions:
            options = []
            for idx, opt in enumerate(q.options_text.split("||")):
                text = opt.strip()
                if len(text) >= 2 and text[0].isalpha() and text[1] in {".", "、", ")"}:
                    text = text[2:].lstrip()
                letter = chr(ord("A") + idx)
                options.append({"letter": letter, "text": text})
            processed.append({"obj": q, "options": options})

        return render_template("exam_take.html", exam=exam, questions=processed)

    @app.route("/exams/<int:exam_id>/review")
    @login_required
    def review_exam(exam_id):
        """已完成试卷的解析页（只读，不可重新作答）"""
        db = get_db()
        user = current_user()
        exam = db.get(Exam, exam_id)
        if not exam:
            flash("试卷不存在。", "danger")
            return redirect(url_for("exams"))

        attempt = (
            db.query(ExamAttempt)
            .filter_by(exam_id=exam.id, user_id=user.id)
            .order_by(ExamAttempt.submitted_at.desc())
            .first()
        )
        if not attempt:
            flash("你还未完成该试卷，请先作答。", "warning")
            return redirect(url_for("take_exam", exam_id=exam_id))

        # 取该次作答的所有答案，并关联题目
        answers = (
            db.query(ExamAnswer)
            .filter_by(attempt_id=attempt.id)
            .all()
        )
        # 构建 {question_id: ExamAnswer} 便于模板查找
        answer_map = {a.question_id: a for a in answers}

        # 按顺序取题目
        links = (
            db.query(ExamQuestion)
            .filter_by(exam_id=exam.id)
            .order_by(ExamQuestion.order)
            .all()
        )
        questions = [l.question for l in links]

        # 和 take_exam 一样处理选项显示
        processed = []
        for q in questions:
            options = []
            for idx, opt in enumerate(q.options_text.split("||")):
                text = opt.strip()
                if len(text) >= 2 and text[0].isalpha() and text[1] in {".", "、", ")"}:
                    text = text[2:].lstrip()
                letter = chr(ord("A") + idx)
                options.append({"letter": letter, "text": text})
            user_ans = answer_map.get(q.id)
            processed.append({
                "obj": q,
                "options": options,
                "user_option": user_ans.user_option if user_ans else None,
                "is_correct": user_ans.is_correct if user_ans else False,
            })

        total = len(questions)
        score = attempt.score

        return render_template(
            "exam_review.html",
            exam=exam,
            questions=processed,
            total=total,
            score=score,
            submitted_at=attempt.submitted_at,
        )
    # ----------------- 路由：AI 学习助手 -----------------

    @app.route("/assistant/ask", methods=["POST"])
    @login_required
    def assistant_ask():
        """AJAX 接口：接收问题，返回 AI 回答（JSON）"""
        from flask import jsonify
        history  = session.get("assistant_history", [])
        question = (request.get_json(silent=True) or {}).get("question", "").strip()

        if not question:
            return jsonify({"error": "问题不能为空"}), 400

        history.append({
            "role":    "user",
            "content": question,
            "time":    now_cst().strftime("%Y-%m-%d %H:%M"),
        })

        reply = "（后端未正确配置 DeepSeek API 密钥或地址，暂时无法请求真实模型，请管理员检查服务器配置。）"

        if DEEPSEEK_API_KEY and DEEPSEEK_API_URL:
            try:
                ds_messages = [{
                    "role":    "system",
                    "content": (
                        "你是一名中文信息安全教学助手，面向学生与教师，回答要准确、简洁，"
                        "结合信息安全基础、常见攻击与防护、密码学、日志与合规等内容。"
                    ),
                }]
                for m in history[-8:]:
                    ds_messages.append({"role": m["role"], "content": m["content"]})

                headers = {
                    "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
                    "Content-Type":  "application/json",
                }
                payload = {
                    "model":       os.getenv("DEEPSEEK_MODEL", "deepseek-chat"),
                    "messages":    ds_messages,
                    "temperature": 0.7,
                }
                resp = requests.post(DEEPSEEK_API_URL, headers=headers, json=payload, timeout=30)
                resp.raise_for_status()
                data = resp.json()
                reply_content = (
                    data.get("choices", [{}])[0]
                        .get("message", {})
                        .get("content")
                )
                if reply_content:
                    reply = reply_content.strip()
            except Exception as e:  # noqa: BLE001
                reply = f"调用 DeepSeek 接口失败：{e}"

        history.append({
            "role":    "assistant",
            "content": reply,
            "time":    now_cst().strftime("%Y-%m-%d %H:%M"),
        })
        session["assistant_history"] = history[-20:]
        session.modified = True
        return jsonify({"reply": reply, "time": now_cst().strftime("%Y-%m-%d %H:%M")})

    @app.route("/assistant", methods=["GET", "POST"])
    @login_required
    def assistant():
        # 从 session 取最近的对话历史
        history = session.get("assistant_history", [])

        if request.method == "POST":
            # 只处理"清空历史"操作，问答改由 /assistant/ask AJAX 接口处理
            action = request.form.get("action", "")
            if action == "clear":
                history = []
                session["assistant_history"] = history
                flash("已清空当前会话历史。", "info")
                return redirect(url_for("assistant"))
        return render_template("assistant.html", messages=history)

    # ----------------- 路由：管理员 - 用户管理 -----------------

    @app.route("/admin/users")
    @login_required
    @role_required("admin", "teacher")
    def admin_users():
        db = get_db()

        # 关键修改：按角色优先级排序（admin > teacher > student），同角色再按ID排序
        users = db.query(User).order_by(
            # 角色优先级：admin=0, teacher=1, student=2
            case(
                (User.role == "admin", 0),
                (User.role == "teacher", 1),
                else_=2
            ),
            User.id.asc()  # 同角色按ID升序
        ).all()

        return render_template("admin_users.html", users=users)

    @app.post("/admin/users/add")
    @login_required
    @role_required("admin")
    def admin_add_user():
        db = get_db()
        username = request.form.get("username", "").strip()
        name = request.form.get("name", "").strip()
        role = request.form.get("role", "student")
        password = request.form.get("password", "").strip() or "123456"

        if not username:
            flash("用户名不能为空。", "warning")
            return redirect(url_for("admin_users"))

        if db.query(User).filter_by(username=username).first():
            flash("用户名已存在。", "danger")
            return redirect(url_for("admin_users"))

        user = User(
            username=username,
            name=name,
            role=role,
            password_hash=generate_password_hash(password),
        )
        db.add(user)
        db.commit()
        flash("用户创建成功。", "success")
        return redirect(url_for("admin_users"))

    @app.post("/admin/users/<int:user_id>/toggle")
    @login_required
    @role_required("admin", "teacher")
    def admin_toggle_user(user_id):
        db = get_db()
        target_user = db.get(User, user_id)
        if not target_user:
            flash("用户不存在。", "danger")
            return redirect(url_for("admin_users"))

        current = current_user()

        # ==================== 核心防护 ====================
        # 1. 禁止禁用自己
        if target_user.id == current.id:
            flash("你不能禁用自己的账号！", "danger")
            return redirect(url_for("admin_users"))

        # 2. 高权限用户之间不能互相封禁（admin 和 teacher 互保）
        privileged_roles = {"admin", "teacher"}
        if target_user.role in privileged_roles and current.role in privileged_roles:
            flash("高权限账号之间不能互相禁用！", "danger")
            return redirect(url_for("admin_users"))

        # 3. 禁止禁用最后一个高权限活跃账号
        if target_user.role in privileged_roles and target_user.status == "active":
            active_privileged = db.query(User).filter(
                User.role.in_(["admin", "teacher"]),
                User.status == "active"
            ).count()
            if active_privileged <= 1:
                flash("无法操作：系统中必须至少保留一位高权限活跃账号！", "danger")
                return redirect(url_for("admin_users"))

        # 执行禁用/启用
        target_user.status = "disabled" if target_user.status == "active" else "active"
        db.commit()

        action = "禁用" if target_user.status == "disabled" else "启用"
        flash(f"已{action}用户：{target_user.username}（{target_user.role}）", "success")
        return redirect(url_for("admin_users"))

    @app.post("/admin/users/<int:user_id>/reset_password")
    @login_required
    @role_required("admin")
    def admin_reset_password(user_id):
        db = get_db()
        user = db.get(User, user_id)
        if not user:
            flash("用户不存在。", "danger")
            return redirect(url_for("admin_users"))
        user.password_hash = generate_password_hash("123456")
        db.commit()
        flash("密码已重置为 123456。", "info")
        return redirect(url_for("admin_users"))

    @app.post("/admin/users/<int:user_id>/change_role")
    @login_required
    @role_required("admin", "teacher")
    def admin_change_role(user_id):
        db = get_db()
        target_user = db.get(User, user_id)
        if not target_user:
            flash("用户不存在。", "danger")
            return redirect(url_for("admin_users"))

        new_role = request.form.get("role")
        if new_role not in ("student", "teacher", "admin"):
            flash("无效的角色。", "danger")
            return redirect(url_for("admin_users"))

        current = current_user()

        # 1. 禁止修改自己的角色
        if target_user.id == current.id:
            flash("你不能修改自己的角色！", "danger")
            return redirect(url_for("admin_users"))

        # 2. 高权限用户之间不允许降级为 student
        privileged_roles = {"admin", "teacher"}
        if target_user.role in privileged_roles and new_role == "student":
            flash("不能将高权限账号降级为普通学生！", "danger")
            return redirect(url_for("admin_users"))

        # 3. 防止降级后系统中没有高权限账号
        if target_user.role in privileged_roles and new_role == "student":
            active_privileged = db.query(User).filter(
                User.role.in_(["admin", "teacher"]),
                User.status == "active"
            ).count()
            if active_privileged <= 1:
                flash("无法操作：必须至少保留一位高权限账号！", "danger")
                return redirect(url_for("admin_users"))

        # 执行修改
        old_role = target_user.role
        target_user.role = new_role
        db.commit()

        flash(f"已将 {target_user.username} 的角色从 {old_role} 修改为 {new_role}。", "success")
        return redirect(url_for("admin_users"))
    # ====================== 新增：删除用户 ======================
    # ====================== 删除用户（已修复 SQLite 兼容性） ======================
    @app.post("/admin/users/<int:user_id>/delete")
    @login_required
    @role_required("admin", "teacher")
    def admin_delete_user(user_id):
        db = get_db()
        target_user = db.get(User, user_id)
        if not target_user:
            flash("用户不存在。", "danger")
            return redirect(url_for("admin_users"))

        current = current_user()

        # ==================== 安全防护 ====================
        if target_user.id == current.id:
            flash("你不能删除自己的账号！", "danger")
            return redirect(url_for("admin_users"))

        privileged_roles = {"admin", "teacher"}
        if target_user.role in privileged_roles and current.role in privileged_roles:
            flash("高权限账号之间不能互相删除！", "danger")
            return redirect(url_for("admin_users"))

        if target_user.role in privileged_roles:
            active_privileged = db.query(User).filter(
                User.role.in_(["admin", "teacher"]),
                User.status == "active"
            ).count()
            if active_privileged <= 1:
                flash("无法删除：必须至少保留一位高权限活跃账号！", "danger")
                return redirect(url_for("admin_users"))

        # ==================== 执行删除（修复版） ====================
        username = target_user.username

        try:
            # 1. 删除该用户的考试答案
            db.query(ExamAnswer).filter(
                ExamAnswer.attempt_id.in_(
                    db.query(ExamAttempt.id).filter_by(user_id=target_user.id).subquery()
                )
            ).delete(synchronize_session=False)

            # 2. 删除该用户的考试记录
            db.query(ExamAttempt).filter_by(user_id=target_user.id).delete(synchronize_session=False)

            # 3. 删除学习进度
            db.query(LearningProgress).filter_by(user_id=target_user.id).delete(synchronize_session=False)

            # 4. 删除用户本身
            db.delete(target_user)
            db.commit()

            flash(f"用户 {username} 已永久删除。", "success")

        except Exception as e:
            db.rollback()
            flash(f"删除失败：{str(e)}", "danger")

        return redirect(url_for("admin_users"))

    # ----------------- 路由：留言区 -----------------

    @app.route("/messages", methods=["GET", "POST"])
    @login_required
    def messages():
        db   = get_db()
        user = current_user()

        if request.method == "POST":
            content   = request.form.get("content", "").strip()
            parent_id = request.form.get("parent_id") or None

            if not content:
                flash("留言内容不能为空。", "warning")
                return redirect(url_for("messages"))
            if len(content) > 500:
                flash("留言内容不能超过 500 字。", "warning")
                return redirect(url_for("messages"))

            msg = Message(
                user_id   = user.id,
                content   = content,
                parent_id = int(parent_id) if parent_id else None,
            )
            db.add(msg)
            db.commit()
            flash("留言发表成功。", "success")
            return redirect(url_for("messages"))

        # 只查顶层留言，回复通过 ORM relationship 自动加载
        msg_list = (
            db.query(Message)
            .filter(Message.parent_id == None)  # noqa: E711
            .order_by(Message.created_at.desc())
            .all()
        )
        return render_template("messages.html", msg_list=msg_list)

    @app.post("/messages/<int:msg_id>/delete")
    @login_required
    def delete_message(msg_id):
        db   = get_db()
        user = current_user()
        msg  = db.get(Message, msg_id)

        if not msg:
            flash("留言不存在。", "danger")
            return redirect(url_for("messages"))

        if msg.user_id != user.id and user.role not in ("teacher", "admin"):
            flash("无权删除该留言。", "danger")
            return redirect(url_for("messages"))

        for reply in list(msg.replies):
            db.delete(reply)
        db.delete(msg)
        db.commit()
        flash("留言已删除。", "info")
        return redirect(url_for("messages"))

        # ----------------- 路由：知识库管理 -----------------

    @app.route("/admin/knowledge")
    @login_required
    @role_required("admin", "teacher")
    def admin_knowledge():
        db = get_db()
        units = db.query(KnowledgeUnit).order_by(KnowledgeUnit.order, KnowledgeUnit.id).all()
        return render_template("admin_knowledge.html", units=units)

    @app.route("/admin/knowledge/new", methods=["GET", "POST"])
    @login_required
    @role_required("admin", "teacher")
    def admin_knowledge_new():
        db = get_db()
        # 取现有模块名供 datalist 补全
        modules = [r[0] for r in db.query(KnowledgeUnit.module).distinct().all()]

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            module = request.form.get("module", "").strip()
            content = request.form.get("content", "").strip()
            order = request.form.get("order", "0").strip()

            if not title or not module or not content:
                flash("标题、所属模块和正文内容不能为空。", "warning")
                return render_template("admin_knowledge_form.html",
                                       is_edit=False, unit=None, modules=modules)

            try:
                order = int(order)
            except ValueError:
                order = 0

            unit = KnowledgeUnit(title=title, module=module, content=content, order=order)
            db.add(unit)
            db.commit()
            flash(f"知识单元「{title}」已创建。", "success")
            return redirect(url_for("admin_knowledge"))

        return render_template("admin_knowledge_form.html",
                               is_edit=False, unit=None, modules=modules)

    @app.route("/admin/knowledge/<int:unit_id>/edit", methods=["GET", "POST"])
    @login_required
    @role_required("admin", "teacher")
    def admin_knowledge_edit(unit_id):
        db = get_db()
        unit = db.get(KnowledgeUnit, unit_id)
        if not unit:
            flash("知识单元不存在。", "danger")
            return redirect(url_for("admin_knowledge"))

        modules = [r[0] for r in db.query(KnowledgeUnit.module).distinct().all()]

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            module = request.form.get("module", "").strip()
            content = request.form.get("content", "").strip()
            order = request.form.get("order", "0").strip()

            if not title or not module or not content:
                flash("标题、所属模块和正文内容不能为空。", "warning")
                return render_template("admin_knowledge_form.html",
                                       is_edit=True, unit=unit, modules=modules)
            try:
                order = int(order)
            except ValueError:
                order = unit.order

            unit.title = title
            unit.module = module
            unit.content = content
            unit.order = order
            db.commit()
            flash(f"知识单元「{title}」已更新。", "success")
            return redirect(url_for("admin_knowledge"))

        return render_template("admin_knowledge_form.html",
                               is_edit=True, unit=unit, modules=modules)

    @app.post("/admin/knowledge/<int:unit_id>/delete")
    @login_required
    @role_required("admin", "teacher")
    def admin_knowledge_delete(unit_id):
        db = get_db()
        unit = db.get(KnowledgeUnit, unit_id)
        if not unit:
            flash("知识单元不存在。", "danger")
            return redirect(url_for("admin_knowledge"))

        title = unit.title
        # 级联删除关联的学习进度记录
        db.query(LearningProgress).filter_by(knowledge_id=unit_id).delete(synchronize_session=False)
        db.delete(unit)
        db.commit()
        flash(f"知识单元「{title}」及相关学习进度已删除。", "info")
        return redirect(url_for("admin_knowledge"))

    # ----------------- 路由：试卷管理 -----------------

    @app.route("/admin/exams")
    @login_required
    @role_required("admin", "teacher")
    def admin_exams():
        db = get_db()
        exam_list = db.query(Exam).order_by(Exam.created_at.desc()).all()
        # 附带每张试卷的题目数
        exams_with_count = [
            (e, db.query(ExamQuestion).filter_by(exam_id=e.id).count())
            for e in exam_list
        ]
        return render_template("admin_exams.html", exams=exams_with_count)

    @app.route("/admin/exams/new", methods=["GET", "POST"])
    @login_required
    @role_required("admin", "teacher")
    def admin_exam_new():
        db = get_db()
        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()

            if not title:
                flash("试卷标题不能为空。", "warning")
                return render_template("admin_exam_form.html", is_edit=False, exam=None)

            exam = Exam(title=title, description=description or None)
            db.add(exam)
            db.commit()
            flash(f"试卷「{title}」已创建，请继续添加题目。", "success")
            return redirect(url_for("admin_exam_questions", exam_id=exam.id))

        return render_template("admin_exam_form.html", is_edit=False, exam=None)

    @app.route("/admin/exams/<int:exam_id>/edit", methods=["GET", "POST"])
    @login_required
    @role_required("admin", "teacher")
    def admin_exam_edit(exam_id):
        db = get_db()
        exam = db.get(Exam, exam_id)
        if not exam:
            flash("试卷不存在。", "danger")
            return redirect(url_for("admin_exams"))

        if request.method == "POST":
            title = request.form.get("title", "").strip()
            description = request.form.get("description", "").strip()

            if not title:
                flash("试卷标题不能为空。", "warning")
                return render_template("admin_exam_form.html", is_edit=True, exam=exam)

            exam.title = title
            exam.description = description or None
            db.commit()
            flash(f"试卷「{title}」已更新。", "success")
            return redirect(url_for("admin_exams"))

        return render_template("admin_exam_form.html", is_edit=True, exam=exam)

    @app.post("/admin/exams/<int:exam_id>/delete")
    @login_required
    @role_required("admin", "teacher")
    def admin_exam_delete(exam_id):
        db = get_db()
        exam = db.get(Exam, exam_id)
        if not exam:
            flash("试卷不存在。", "danger")
            return redirect(url_for("admin_exams"))

        title = exam.title
        try:
            # 1. 删除该试卷所有作答的答案明细
            attempt_ids = [
                r.id for r in db.query(ExamAttempt.id).filter_by(exam_id=exam_id).all()
            ]
            if attempt_ids:
                db.query(ExamAnswer).filter(
                    ExamAnswer.attempt_id.in_(attempt_ids)
                ).delete(synchronize_session=False)

            # 2. 删除作答记录
            db.query(ExamAttempt).filter_by(exam_id=exam_id).delete(synchronize_session=False)

            # 3. 删除题目关联
            db.query(ExamQuestion).filter_by(exam_id=exam_id).delete(synchronize_session=False)

            # 4. 删除试卷本身
            db.delete(exam)
            db.commit()
            flash(f"试卷「{title}」及所有相关数据已删除。", "info")
        except Exception as e:
            db.rollback()
            flash(f"删除失败：{e}", "danger")

        return redirect(url_for("admin_exams"))

    # ----------------- 路由：试卷题目管理 -----------------

    @app.route("/admin/exams/<int:exam_id>/questions")
    @login_required
    @role_required("admin", "teacher")
    def admin_exam_questions(exam_id):
        db = get_db()
        exam = db.get(Exam, exam_id)
        if not exam:
            flash("试卷不存在。", "danger")
            return redirect(url_for("admin_exams"))

        links = (
            db.query(ExamQuestion)
            .filter_by(exam_id=exam_id)
            .order_by(ExamQuestion.order)
            .all()
        )
        questions = [{"link": lk, "question": lk.question} for lk in links]
        return render_template("admin_exam_questions.html", exam=exam, questions=questions)

    @app.post("/admin/exams/<int:exam_id>/questions/add")
    @login_required
    @role_required("admin", "teacher")
    def admin_question_add(exam_id):
        db = get_db()
        exam = db.get(Exam, exam_id)
        if not exam:
            flash("试卷不存在。", "danger")
            return redirect(url_for("admin_exams"))

        stem = request.form.get("stem", "").strip()
        opt_a = request.form.get("opt_a", "").strip()
        opt_b = request.form.get("opt_b", "").strip()
        opt_c = request.form.get("opt_c", "").strip()
        opt_d = request.form.get("opt_d", "").strip()
        correct_option = request.form.get("correct_option", "A").strip().upper()
        explanation = request.form.get("explanation", "").strip()
        order = request.form.get("order", "0").strip()

        if not stem or not opt_a or not opt_b or not opt_c or not opt_d:
            flash("题干和四个选项均不能为空。", "warning")
            return redirect(url_for("admin_exam_questions", exam_id=exam_id))

        if correct_option not in ("A", "B", "C", "D"):
            flash("正确答案必须是 A/B/C/D 之一。", "warning")
            return redirect(url_for("admin_exam_questions", exam_id=exam_id))

        try:
            order = int(order)
        except ValueError:
            order = 0

        options_text = f"{opt_a}||{opt_b}||{opt_c}||{opt_d}"

        question = Question(
            stem=stem,
            options_text=options_text,
            correct_option=correct_option,
            explanation=explanation or None,
        )
        db.add(question)
        db.flush()

        link = ExamQuestion(exam_id=exam_id, question_id=question.id, order=order)
        db.add(link)
        db.commit()

        flash("题目已添加。", "success")
        return redirect(url_for("admin_exam_questions", exam_id=exam_id))

    @app.post("/admin/exams/<int:exam_id>/questions/<int:question_id>/delete")
    @login_required
    @role_required("admin", "teacher")
    def admin_question_delete(exam_id, question_id):
        db = get_db()
        link = (
            db.query(ExamQuestion)
            .filter_by(exam_id=exam_id, question_id=question_id)
            .first()
        )
        if not link:
            flash("题目不存在于该试卷。", "danger")
            return redirect(url_for("admin_exam_questions", exam_id=exam_id))

        db.delete(link)
        # Question 本体保留（其他试卷可能复用），只删关联
        db.commit()
        flash("题目已从试卷中移除。", "info")
        return redirect(url_for("admin_exam_questions", exam_id=exam_id))

    return app


if __name__ == "__main__":
    init_db()
    app = create_app()
    app.run(debug=True)

