 基于大模型的信息安全教育平台

> 毕业设计项目 · 基于 Flask + DeepSeek API 构建的一站式信息安全学习与练测平台

 技术栈

- 后端：Python 3 + Flask
- 数据库：SQLite + SQLAlchemy ORM
- 前端：Bootstrap 5 + 自定义 CSS
- AI：DeepSeek API（多轮对话）

 主要功能

- 用户认证：注册 / 登录 / 图形验证码 / 防暴力破解 / 三级角色权限
- 知识学习：模块化知识单元 + 学习进度追踪
- 在线测试：试卷作答 / 自动评分 / 错题解析（已完成试卷不可重复作答）
- AI 助手：接入 DeepSeek 大模型，支持信息安全专项多轮问答
- 资料中心：课件上传 / 下载 / 在线预览
- 留言区：师生互动 / 回复 / 删除
- 管理后台：用户管理 / 知识库管理 / 试卷题目管理

 运行方式

1. 安装依赖
bash
   pip install -r requirements.txt


2. 配置环境变量，项目根目录新建 .env：
DEEPSEEK_API_KEY=你的API Key
SECRET_KEY=任意随机字符串

3. 启动项目
bash
   python app.py


4. 浏览器访问 http://127.0.0.1:5000
