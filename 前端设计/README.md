# 知更智护前端原型

## 直接查看

双击 `index.html`，使用 Edge 或 Chrome 打开。

手机预览：

1. 在 Edge 中按 `F12`。
2. 点击开发者工具左上角的设备图标。
3. 选择 iPhone 14 Pro 或宽度为 390px 的手机尺寸。

## 页面与功能

- `index.html`：首页，已更新为“知更智护”品牌
- `consult.html`：AI 问诊，支持症状快捷选择、语音转写模拟、补充描述和刷新回复
- `chat.html`：AI 陪聊，支持快捷倾诉、文字/语音输入、五档心情选择和危机关键词提示
- `relation.html`：关系咨询，支持专家分类、四类话题切换、快捷表达和沟通建议
- `pages.css`：三个内页共用的视觉样式
- 390px 手机优先布局、暖粉色视觉风格与磨砂卡片
- 所有健康数据均标注为演示数据，不进行疾病诊断

## 页面关系

首页的“AI 问诊”“AI 陪伴”“关系咨询”三张卡片分别进入：

- `consult.html`
- `chat.html`
- `relation.html`

每个内页左上角均可返回首页。

## 后续正式软件

- UI 设计与交付：Figma
- 真实 App 开发：Flutter
- 代码编辑：Visual Studio Code
- Android 真机调试：Android Studio

本 HTML 用于可点击演示、视觉确认和前端整合。真实 App 应以这些页面为设计依据，由团队前端使用 Flutter 实现。
