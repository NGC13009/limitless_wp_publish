# 测试文章二：代码与扩展语法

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
