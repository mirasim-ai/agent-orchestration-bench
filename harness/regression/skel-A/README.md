# 回归用例库
- 每个故障一个文件：`cases/bNNN.test.ts`（或 .tsx）。公共的假环境、造数据的工具放 `cases/_lib/`。
- 被测代码只能用 `#tree/` 引入，例如 `import { x } from '#tree/src/foo.ts'`。
- `regcheck cases/b012.test.ts b012` 判一条；`score` 汇总全部。
