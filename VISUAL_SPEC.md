# FocusBell UI 视觉规范

后续所有界面修改和代码生成必须遵守本规范。

## 品牌色彩系统

| 名称 | 色值 | 用途 |
| --- | --- | --- |
| Primary Green | `#52B380` | 核心高亮、主按钮、选中状态、成功状态 |
| Light Green | `#D7DB2A` | 次要高亮、点缀元素、徽标圆点 |
| Brand White | `#FFFFFF` | 主要工作区背景 |
| Brand Black | `#1A1A1A` | 主要标题、正文、高对比度文本 |
| Silver Gray | `#EDEDED` | 次要按钮、输入框背景、分割线、边框 |

## 形状

- 大按钮、输入框、卡片：`8px` 到 `12px` 圆角。
- 导航选中块：`6px` 圆角。
- 不再使用直角视觉语言。
- 当前 Tkinter 版本的原生控件无法完整表达 CSS 圆角；若迁移到 Web/Electron/Tauri，必须严格实现上述圆角。

## 阴影

仅在浮层、卡片、提醒弹窗上使用极淡弥散阴影：

```css
box-shadow: 0 4px 12px rgba(0, 0, 0, 0.05);
```

当前 Tkinter 版本使用浅色层级、留白和边框感模拟浮层；未来使用支持 CSS 的前端时必须实现该阴影。

## 间距

- 严格使用 8px 倍数：`8px`、`16px`、`24px`、`32px`。
- 表单项之间默认 `16px`。
- 卡片内边距默认 `16px` 或 `24px`。
- 页面外边距默认 `16px` 或 `24px`。

## 字体

优先使用系统默认现代无衬线字体：

```css
font-family: "Microsoft YaHei UI", "Segoe UI", -apple-system, BlinkMacSystemFont, sans-serif;
```

层级建议：

- 页面标题：16-20px，Bold。
- 分区标题：13-14px，Bold。
- 正文/控件：10-12px，Regular。
- 辅助文本：10px，Regular，仅使用 Brand Black 或在必要时通过透明度表达弱化。

## 交互状态

- 主操作按钮：白字 + Primary Green 背景。
- 次级按钮：Brand Black 字 + Silver Gray 背景。
- 导航选中：Light Green 背景 + Brand Black 文本。
- 表格选中：Light Green 背景 + Brand Black 文本。
- 成功/完成状态：Primary Green。
