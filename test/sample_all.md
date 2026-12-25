# 测试文章一：基础语法

这是一个用于测试 **基础 Markdown 语法** 的文章。用于验证 GUI 单篇发布功能。

## 段落与文本格式

普通段落，含 **加粗**、*斜体*、`行内代码`、~~删除线~~、==高亮==。

## 标题层级

### 三级标题

#### 四级标题

##### 五级标题

## 列表

### 无序列表

- 第一项
- 第二项
  - 嵌套子项 A
  - 嵌套子项 B
- 第三项

### 有序列表

1. 步骤一
2. 步骤二
3. 步骤三

## 引用

> 这是一段引用。
>
> 引用中的第二段。

## 分隔线

上方文字

---

下方文字

## 链接与图片

[NGC13009 的博客](https://limitless.net.cn)

## 表格

| 名称 | 数值 | 说明 |
|------|------|------|
| alpha | 1 | 第一个 |
| beta | 2 | 第二个 |
| gamma | 3 | 第三个 |

---

*本文用于 GUI 手动测试，发布后可删除。*

本文用于测试 **代码块、数学公式、任务列表、脚注** 等扩展语法。
建议用「草稿」状态发布，避免污染站点。

## 代码块

### Python

```python
def fibonacci(n):
    """生成斐波那契数列前 n 项"""
    a, b = 0, 1
    result = []
    for _ in range(n):
        result.append(a)
        a, b = b, a + b
    return result

if __name__ == "__main__":
    print(fibonacci(10))
```

### JavaScript

```javascript
function fetchPosts(url) {
    return fetch(url)
        .then(res => res.json())
        .then(data => console.log(data));
}
```

### 行内代码

使用 `pip install PyQt6` 安装依赖，运行 `python wp_publisher_GUI.py` 启动。

## 任务列表

- [x] 实现单篇发布
- [x] 实现批量发布
- [x] 配色调整
- [ ] 实际发布测试
- [ ] 删除测试文章

## 数学公式

行内公式 \( E = mc^2 \)，行间公式：

\[ \int_{0}^{\infty} e^{-x^2} dx = \frac{\sqrt{\pi}}{2} \]

## 脚注

正文中引用脚注[^1]，文末自动生成列表。

[^1]: 这是脚注的正文内容。

## 列表内嵌代码块

- 第一项：普通文字
- 第二项含代码块：

    ```python
    print("列表内嵌代码块")
    ```

- 第三项：普通文字

## 提示块

!!! note
    这是一个提示块。

!!! warning
    这是一个警告提示。

---

*本文用于 GUI 手动测试，发布后可删除。*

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
> - 引用内无序子项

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

## 表格对齐

全列居中（`:---:`）：

| 名称 | 数值 | 说明 |
|:----:|:----:|:----:|
| alpha | 1 | 第一个 |
| beta | 2 | 第二个 |

混合对齐（左/中/右）：

| 左对齐 | 居中对齐 | 右对齐 |
|:-------|:--------:|-------:|
| 左内容 | 中内容 | 右内容 |
| 左内容 | 中内容 | 右内容 |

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
