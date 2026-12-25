# 测试文章三：图表与复杂结构

本文用于测试 **Mermaid 图表、嵌套结构、特殊字符** 等高级语法。
建议用「草稿」状态发布，避免污染站点。

## Mermaid 流程图

```mermaid
graph TD
    A[开始] --> B{是否已安装?}
    B -- 是 --> C[启动 GUI]
    B -- 否 --> D[安装依赖]
    D --> C
    C --> E{用户操作}
    E -- 发布 --> F[调用 publish_article]
    E -- 更新 --> G[调用 update_article]
    E -- 删除 --> H[调用 delete_post]
    F --> I[写入日志]
    G --> I
    H --> I
    I --> J[完成]
```

## Mermaid 时序图

```mermaid
sequenceDiagram
    participant U as 用户
    participant G as GUI
    participant W as Worker线程
    participant API as WordPress
    U->>G: 点击发布
    G->>W: start worker
    W->>API: POST /wp/v2/posts
    API-->>W: 201 Created
    W->>G: signal finished
    G->>U: 显示成功
```

## 嵌套引用与列表

> 引用内的列表：
>
> 1. 引用内有序项 A
> 2. 引用内有序项 B
>
>   - 引用内无序子项

## HTML 特殊字符

< 小于号 > 大于号 & 与号 " 引号

包含 HTML 标签的代码：

```html
<div class="container">
  <p style="color: red;">HTML 代码块</p>
</div>
```

## 长正文段落

本段用于测试长段落在日志输出区的换行显示，以及发布成功后链接是否正确显示。
应当看到：发布成功日志中包含文章 ID、文章链接、状态三个字段，链接可被复制。
检查 `wp_publisher.py` 的 `publish_article` 函数输出格式：文章ID、链接、状态。
本段用于测试长段落在日志输出区的换行显示，以及发布成功后链接是否正确显示。
本段用于测试长段落在日志输出区的换行显示，以及发布成功后链接是否正确显示。

## 表格内含公式

| 公式 | 说明 |
|------|------|
| \( a^2 + b^2 = c^2 \) | 勾股定理 |
| \( \pi r^2 \) | 圆面积 |

## 多段代码块连排

```python
# 第一段
print("A")
```

```python
# 第二段
print("B")
```

```python
# 第三段
print("C")
```

## 标题中的特殊字符

### 标题 - 含连字符
### 标题：含冒号
### 标题（含括号）

---

*本文用于 GUI 手动测试，发布后可删除。*
