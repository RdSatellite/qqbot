# 笔记：Polisher 长上下文的缓存命中率问题

> 记录时间：2026-12-13
> 相关代码：`app/agent/polisher/impls/levelt.py`、`app/agent/polisher/structured.py`

## 观察

原本对 Polisher 开销的估计是按「小工具」量级算的：`qq_guy`、`laconic` 这类组件都刻意限制在极小的 ctx 里，单次调用成本很低。

但携带长上下文的组件（如 Levelt 注入 work-memory、场景、概念卡片）会改变这个量级：

- 当 work-memory 注入成为一次调用的**主要输入开销**时，它的 token 消耗量级**远大于**原本预计的小组件开销；
- 多个长 ctx 组件串行调用时，这个开销会重复叠加。

## 推论：考虑改用「稳定前缀 + 逐个工具调用」的 Agent

考虑到缓存命中率：

- 每个 Polisher 各自拼 prompt、各自调用，前缀各不相同，命中率低，长上下文部分每次都要重新计费；
- 若把这一串 Polisher 的调用改成一个 Agent：**固定、共享的前缀**（system prompt / 工具定义 / work-memory 注入）在前，Agent 用 tool call **逐个**完成原本各 Polisher 的工作，则前缀可被缓存复用，后续每一轮只增量计费本轮新增的 tool 调用。

也就是说，把「多个各自的子 pipeline 调用」重组为「一个有稳定前缀、逐个调用工具的 Agent」，以缓存换掉长上下文的重复输入开销。

## 待验证

- 稳定前缀的边界在哪：哪些部分（system prompt、工具 schema、work-memory）可以固化，哪些是每轮变化的场景/消息；
- 逐个工具调用的行为是否与现有 Polisher 串行链等价（尤其 Levelt → Smeily 的 `extra` 传递）；
- 缓存命中率提升是否足以覆盖 Agent 循环本身带来的额外轮次。
