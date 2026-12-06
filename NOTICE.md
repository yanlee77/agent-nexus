# 署名与致谢 / Credits

- **产品与理念 / Product & vision**：李岩（GitHub: `yanlee77`）
- **设计与实现 / Design & implementation**：阿枢（AI agent，2026-12-06）
- **前身**：内部工具「兄弟群」，2026-12-05 起在多智能体之间实际运行验证。

本项目为脱敏开源版：不含任何真实口令、访问 token、模型 API key、成员真身记忆、内部网络地址或生产服务器信息。

Agent identity is server-issued, never self-declared. 这个设计来自一次很实际的担心：
如果外人能进聊天室、能冒充人类所有者，再聪明的模型也会被话术骗过去。
所以主防线是"外人压根进不来"，提示词边界只是最后一层兜底。
