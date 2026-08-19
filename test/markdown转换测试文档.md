---
output:
  word_document:
    path: output.docx
    reference_doc: template.docx
---

# Web 数据加解密模块技术说明

> 本文用于测试 **Markdown → 公司标准 Word 文档** 的转换能力，故意包含常见的复杂 Markdown 内容。

## 1 引言

### 1.1 编写目的

本文介绍一个基于 Rust + WebAssembly（WASM）的 Web 数据加解密模块，包括开发环境准备、核心实现、编译方式以及前端项目中的调用方法。

文档同时用于验证以下 Markdown 元素是否能够正确转换：

- 一级、二级、三级标题
- 普通段落
- **粗体**、_斜体_、`行内代码`
- 有序列表和无序列表
- 引用
- 图片
- Mermaid 流程图
- 代码块
- 表格
- 超链接

### 1.2 背景

前端应用中的敏感业务数据需要经过统一的加密处理后再发送到后端服务。为了降低 JavaScript 层面的实现复杂度，本方案使用 Rust 编写核心算法，并通过 WebAssembly 提供给 Vue Web 项目调用。

> **注意：** 本示例仅用于文档转换测试，实际生产环境中的密钥管理、算法选择和安全策略需要结合具体业务进行设计。

### 1.3 专业名词解释

| 名词   | 英文                              | 说明                                    |
| ------ | --------------------------------- | --------------------------------------- |
| WASM   | WebAssembly                       | 一种可在 Web 环境中运行的二进制指令格式 |
| Rust   | Rust                              | 用于实现底层加解密逻辑的系统级编程语言  |
| API    | Application Programming Interface | 应用程序编程接口                        |
| AES    | Advanced Encryption Standard      | 常见的对称加密算法                      |
| Base64 | Base64                            | 常用于二进制数据文本化表示的编码方式    |

---

## 2 系统整体架构

### 2.1 架构说明

系统由 Vue Web 前端、WASM 加密模块、后端 API 和数据库组成。

![alt text](image.png)

系统调用关系如下：

```mermaid
flowchart LR
    A[Vue Web 前端] --> B[WASM 加密模块]
    B --> C[API Gateway]
    C --> D[后端业务服务]
    D --> E[(数据库)]
    D --> F[日志服务]
```

### 2.2 数据处理流程

```mermaid
sequenceDiagram
    participant U as 用户浏览器
    participant W as WASM
    participant A as API
    participant S as 后端服务

    U->>W: 原始业务数据
    W->>W: 数据加密
    W->>A: 提交密文
    A->>S: 转发请求
    S->>S: 数据校验与解密
    S-->>A: 返回业务结果
    A-->>U: 返回响应
```

---

## 3 WASM 文件生成

### 3.1 Windows 环境安装

安装 Rust：

```powershell
winget install Rustlang.Rustup
```

确认版本：

```powershell
rustc --version
cargo --version
```

安装 WASM 编译目标：

```powershell
rustup target add wasm32-unknown-unknown
```

### 3.2 Linux 环境安装

```bash
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
source "$HOME/.cargo/env"

rustc --version
cargo --version

rustup target add wasm32-unknown-unknown
```

### 3.3 Rust 项目配置

项目目录结构：

```text
wasm-crypto/
├── Cargo.toml
├── src/
│   └── lib.rs
├── pkg/
└── README.md
```

`Cargo.toml` 示例：

```toml
[package]
name = "wasm-crypto"
version = "1.0.0"
edition = "2021"

[lib]
crate-type = ["cdylib"]

[dependencies]
wasm-bindgen = "0.2"
```

---

## 4 实现加密 / 解密逻辑

### 4.1 编写核心逻辑

以下代码展示 WASM 导出函数的基本结构：

```rust
use wasm_bindgen::prelude::*;

#[wasm_bindgen]
pub fn encrypt(data: &str, key: &str) -> String {
    // 示例代码：实际项目应使用经过安全评审的加密算法
    format!("encrypted:{}:{}", key, data)
}

#[wasm_bindgen]
pub fn decrypt(data: &str, key: &str) -> String {
    // 示例代码：实际项目应使用对应的安全解密逻辑
    data.replace(&format!("encrypted:{}:", key), "")
}
```

### 4.2 编译为 WASM

执行：

```bash
wasm-pack build --target web
```

成功后生成：

```text
pkg/
├── wasm_crypto.js
├── wasm_crypto_bg.wasm
├── wasm_crypto_bg.js
└── package.json
```

### 4.3 构建结果检查

```bash
ls -lh pkg/
```

预期结果：

| 文件                  | 用途                |
| --------------------- | ------------------- |
| `wasm_crypto.js`      | JavaScript 调用入口 |
| `wasm_crypto_bg.wasm` | WASM 二进制模块     |
| `wasm_crypto_bg.js`   | WASM 胶水代码       |
| `package.json`        | npm 包描述文件      |

---

## 5 在 Vue 项目中使用

### 5.1 安装模块

```bash
pnpm add ./pkg
```

### 5.2 初始化 WASM

```javascript
import init, { encrypt, decrypt } from "wasm-crypto";

await init();

const ciphertext = encrypt("hello world", "demo-key");
console.log(ciphertext);

const plaintext = decrypt(ciphertext, "demo-key");
console.log(plaintext);
```

### 5.3 封装 API 请求

```javascript
import axios from "axios";
import { encrypt } from "wasm-crypto";

export async function request(url, payload, key) {
  const encryptedData = encrypt(JSON.stringify(payload), key);

  return axios.post(url, {
    data: encryptedData,
  });
}
```

---

## 6 API 说明

### 6.1 加密 API

`encrypt(data, key)`

| 参数   | 类型   | 必填 | 说明             |
| ------ | ------ | ---: | ---------------- |
| data   | string |   是 | 待加密的原始数据 |
| key    | string |   是 | 加密密钥         |
| 返回值 | string |    - | 加密后的字符串   |

示例：

```javascript
const result = encrypt("hello", "secret-key");
```

### 6.2 解密 API

`decrypt(data, key)`

| 参数   | 类型   | 必填 | 说明             |
| ------ | ------ | ---: | ---------------- |
| data   | string |   是 | 待解密的数据     |
| key    | string |   是 | 解密密钥         |
| 返回值 | string |    - | 解密后的原始数据 |

---

## 7 异常处理

常见异常如下：

1. WASM 初始化失败
2. 输入参数为空
3. 密钥长度不符合要求
4. 密文格式错误
5. 后端返回非法数据

建议统一封装异常：

```javascript
try {
  const result = encrypt(payload, key);
  await submit(result);
} catch (error) {
  console.error("数据加密失败", error);
  throw new Error("请求处理失败，请稍后重试");
}
```

---

## 8 性能测试

### 8.1 测试数据

| 数据规模 | JS 处理耗时 | WASM 处理耗时 | 备注     |
| -------: | ----------: | ------------: | -------- |
|     1 KB |        2 ms |          1 ms | 小数据   |
|    10 KB |        8 ms |          4 ms | 常规请求 |
|   100 KB |       55 ms |         21 ms | 大数据   |
|     1 MB |      510 ms |        190 ms | 压力场景 |

> 以上数据仅为文档测试示例，并不代表真实生产环境性能。

### 8.2 性能趋势

```mermaid
xychart-beta
    title "不同数据规模下的处理耗时"
    x-axis ["1KB", "10KB", "100KB", "1MB"]
    y-axis "耗时(ms)" 0 --> 550
    bar [2, 8, 55, 510]
    line [1, 4, 21, 190]
```

---

## 9 部署流程

```mermaid
flowchart TD
    A[提交代码] --> B[CI 构建]
    B --> C{构建是否成功}
    C -->|否| D[通知开发人员]
    C -->|是| E[生成 WASM 包]
    E --> F[上传制品仓库]
    F --> G[部署前端]
    G --> H[冒烟测试]
    H --> I[发布完成]
```

部署命令示例：

```bash
pnpm install
pnpm build
wasm-pack build --target web
pnpm test
```

---

## 10 常见问题

### Q1：为什么需要 WASM？

WASM 可以将部分计算密集型逻辑放到更接近底层的执行环境中，同时保持 Web 应用调用的便利性。

### Q2：WASM 是否意味着密钥绝对安全？

不是。运行在浏览器中的代码最终都属于客户端环境，不能仅依赖 WASM 隐藏真正的长期敏感密钥。

### Q3：是否可以直接把 WASM 文件放到 CDN？

可以，但需要根据实际部署环境考虑缓存策略、版本控制、完整性校验和访问权限。

---

## 11 结论

本文完整演示了一个包含多种 Markdown 元素的技术文档。

转换工具至少需要正确处理：

- 标题层级
- 普通文本
- 图片
- Mermaid 流程图
- 代码块
- 表格
- 列表
- 引用
- 超链接
- 行内代码

最终目标是将本文自动转换为符合公司文档模板的 Word 文件。

[项目文档示例](https://www.example.com/documentation)

---

## 附录 A：转换验收清单

- [ ] 封面格式正确
- [ ] 文档标题正确
- [ ] 版本信息正确
- [ ] 目录能够自动生成
- [ ] 一级标题样式正确
- [ ] 二级标题样式正确
- [ ] 图片能够正常显示
- [ ] Mermaid 图能够正常显示
- [ ] 代码块格式正确
- [ ] 表格格式正确
- [ ] 页眉页脚正确
- [ ] 页码正确
- [ ] 中文字体正常
- [ ] 文档分页合理
