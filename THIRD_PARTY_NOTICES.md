# 第三方组件说明

- `runtime/xuanshu_mcp/` 包含 [deepseek-harness-liuyao](https://github.com/wangshuo1207/deepseek-harness-liuyao) 0.3.0-alpha.3（Python 版本号 0.3.0a3）本地运行包中的六爻引擎。配套资料单独安装。保留 [MIT 许可原文及版权声明](runtime/xuanshu_mcp/LICENSE)。此处选取六爻所需的模块和数据，调整了历法快照接入、无状态调用和部分跨体系说明，历史由插件本地存储。
- `calendar/` 为外部资料包中计算所用的节气、时区与朔日参考数据。六爻资料的出处及使用范围见 `annotations/liuyao_source_policy_v2.json` 等外部资料。
- JavaScript 和 Python 依赖分别见 package.json、package-lock.json 和 requirements.txt，安装后依照各自许可使用。公开发布前请确认业务代码和配套数据的分发授权。
