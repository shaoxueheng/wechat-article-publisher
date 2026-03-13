# WeChat Article Publisher

将 Markdown 或 HTML 文章一键发布到**微信公众号草稿箱**。

- 自动根据文章内容生成封面图（主题色自动匹配）
- 直接调用微信官方 API，无需第三方服务
- 支持 Markdown / HTML 双格式输入

---

## 环境要求

- Python 3.9+
- `pip install Pillow markdown`
- `.env` 文件中设置 `WECHAT_APP_ID` 和 `WECHAT_APP_SECRET`

## 快速开始

**1. 配置凭据**

在项目目录或家目录创建 `.env` 文件：

```bash
WECHAT_APP_ID=wx你的AppID
WECHAT_APP_SECRET=你的AppSecret
```

获取凭据：微信公众平台 → 设置与开发 → 基本配置 → AppID / AppSecret

> IP 白名单：基本配置 → IP 白名单 → 添加当前机器 IP（否则报 40164 错误）

**2. 验证凭据**

```bash
python scripts/wechat_api.py get-token
```

**3. 发布文章**

```bash
# 发布 Markdown（自动生成封面）
python scripts/wechat_api.py add-draft --markdown /path/to/article.md

# 发布 HTML
python scripts/wechat_api.py add-draft --html /path/to/article.html

# 指定本地图片作封面
python scripts/wechat_api.py add-draft --markdown article.md --cover-image cover.jpg

# 不带封面
python scripts/wechat_api.py add-draft --markdown article.md --no-cover

# 完整选项
python scripts/wechat_api.py add-draft \
  --markdown article.md \
  --title "自定义标题" \
  --author "作者名" \
  --summary "文章摘要" \
  --source-url https://example.com/original
```

成功后输出：

```json
{
  "success": true,
  "media_id": "xxxxxxxxxxxxxxxx",
  "message": "文章已成功发布到公众号草稿箱"
}
```

然后登录 [mp.weixin.qq.com](https://mp.weixin.qq.com) → 草稿箱 → 预览并发布。

---

## 封面图自动生成

根据文章关键词自动选择配色方案，本地用 Pillow 生成 900×500 封面：

| 主题 | 配色 |
|------|------|
| AI / 机器学习 / 大模型 | 深蓝紫渐变 |
| 科技 / 编程 / 开发 | 深蓝青渐变 |
| 商业 / 创业 / 营销 | 深蓝金渐变 |
| 健康 / 医疗 / 运动 | 深绿渐变 |
| 金融 / 投资 / 理财 | 深金渐变 |
| 文化 / 艺术 / 教育 | 深紫粉渐变 |
| 其他 | 默认深蓝紫 |

---

## 常见错误

| 错误码 | 含义 | 解决 |
|--------|------|------|
| 40001 | access_token 无效 | 删除 `~/.wechat_token_cache.json`，重新 get-token |
| 40013 | AppID 无效 | 检查 `.env` 中 WECHAT_APP_ID |
| 40125 | AppSecret 无效 | 检查 `.env` 中 WECHAT_APP_SECRET |
| 40164 | IP 不在白名单 | 微信后台 → 基本配置 → IP 白名单添加当前 IP |
| 45009 | 调用频率超限 | 等待后重试 |
| 48001 | API 未授权 | 微信后台 → 接口权限 → 开启草稿接口 |

---

## 文件结构

```
wechat-article-publisher/
├── scripts/
│   └── wechat_api.py   # 核心脚本
├── SKILL.md            # Claude Code skill 定义
└── README.md
```

---

## 关注公众号

持续更新 AI 与数学科普，用最直白的方式讲清楚每一个核心概念。

<p align="center">
  <img src="assets/wechat_qrcode.jpg" width="200" alt="公众号二维码" />
  <br/>
  <b>扫码关注，获取持续更新</b>
</p>

## License

[MIT](LICENSE)
