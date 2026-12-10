# labs/ — 三个 Lab，都不需要数据集

Lab 的目的不是演示代码能跑，而是让书里的三个抽象变得可触摸：as-of 是什么、回放失败长什么样、
数据清单凭什么能拦住实验。

**三个 Lab 都能在没有下载任何数据的情况下跑完**，只用标准库。这是刻意的：一个需要联网、需要凭据、
需要 2 GB 数据的 Lab，读者第一次跑就会失败，然后跳过。

| Lab | 对应章节 | 跑什么 |
|---|---|---|
| `lab01-manifest-and-fetch` | 第 12 章第五节 | 读数据清单、校验 sha256；没有数据时也能看懂清单结构 |
| `lab02-point-in-time` | 第 7 章、第 12 章第二节 | 同一个问题问三次，看 as-of 的答案为什么不会变 |
| `lab03-replay` | 第 12 章第三节 | 回放三次全对，然后回填一条迟到观测，看回放怎么报错 |

```bash
python3 labs/lab01-manifest-and-fetch/run.py
python3 labs/lab02-point-in-time/run.py
python3 labs/lab03-replay/run.py
```
