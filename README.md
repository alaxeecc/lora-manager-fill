# LoRA Manager Magpie Fill

LoRA Manager 的缺失元数据补全扩展，面向 Windows 便携版 ComfyUI、willmiao 的 ComfyUI-Lora-Manager 和本机 Magpie。

当前维护版本为 **v1.3.2**。它可以让 Magpie 中的 AI 阅读完整模型说明，判断缺失的触发词和推荐强度信息，并保护 LoRA Manager 原生功能已经保存的信息。

## 项目内容

- `src/` 可安装源码与双击脚本
- `releases/` 可直接分发的版本压缩包
- `docs/ROADMAP.md` 后续功能规划
- `CHANGELOG.md` 版本记录

## v1.3.2 能做什么

- 通过 Magpie 调用已配置的 OpenAI 兼容分组
- 可选联网读取 Civitai 和 Hugging Face 的公开说明
- 把完整说明交给 AI 判断，不把文件名、正则命中或单一页面格式当成最终结论
- 仅填写缺失的触发词、推荐强度、最小强度和最大强度
- 保留已有的介绍、备注、触发词和非空使用建议
- 来源身份和已有字段使用确定性校验，AI 只能提交有原文引文的候选
- 原生获取、批量获取和原生 AI 增强写入时进行保护
- 写入前备份，并支持撤销上次写入
- 记录 AI 上次没有找到证据的字段，但这只是审计状态，不会把模型永久隐藏。每次重新扫描都可以再次交给 AI，规则和来源变化也不会阻塞重试
- 仅有强度范围时明确提示初始强度仍由 LoRA Manager 的默认值决定，不擅自把区间中点写成单值
- 将补全按钮移到返回顶部按钮旁边，避免遮挡
- 空结果缓存保存到便携版 ComfyUI 的 `user/LM-Fill/` 目录，随整个目录移动
- Civitai 关联识别支持页面 URL、API URL、嵌套元数据、大小写不同的字段和说明文字中的链接，优先校验版本 ID 与模型 ID，不再只依赖单一字段名
- 兼容常见 LoRA Manager 缓存结构和 OpenAI 兼容网关的分块文本响应，联网补读安全跟随受控的 Hugging Face CDN 跳转
- AI 返回无结果时显示可核对的原文证据，常见 `Trained words` 和 `Activation tokens` 标签可识别，避免把明确的“无触发词限制”误判为“无需触发词”
- “无触发词限制”和 “No trigger restrictions” 不会被误判为无需触发词
- 升级器允许旧扩展目录存在 README、日志等附加文件，并会把无法精确匹配但能确认属于本扩展的目录完整移入备份后再升级
- 通过 `Install.cmd`、`Update.cmd` 和 `Uninstall.cmd` 管理

## 安装

1. 完全退出 ComfyUI。
2. 解压 `releases/LoRA-Manager-Magpie-Fill-v1.3.2.zip`。
3. 双击压缩包中的 `Update.cmd`。也可以把 `src/` 内容作为完整安装包使用。
4. 启动 Magpie 和 ComfyUI，在 LoRA Manager 中刷新页面。

完整的使用说明请查看 [`src/README.md`](src/README.md)。

## 维护原则

- 已有信息默认优先，不覆盖用户已确认的内容。
- 所有写入都尽量保持可回退。
- 新功能先做预览和核对，再写入文件。
- 不把 API 密钥、模型权重、用户目录或个人元数据提交到仓库。
