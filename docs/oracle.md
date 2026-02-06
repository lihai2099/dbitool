# Oracle Notes

## Thin / Thick 模式
- Oracle 12c+ 默认 Thin 模式（无需客户端）
- Oracle 11g 需要 Thick 模式（需安装 Instant Client）

## Instant Client 配置
方式一：加入系统 PATH
方式二：在配置中指定路径：
```json
{
  "type": "oracle",
  "oracle_client_lib_dir": "C:/oracle/instantclient_11_2",
  "force_thick_mode": true
}
```

## 常见错误
- `DPI-1047` 通常表示缺少客户端或路径未正确配置。

## CDB/PDB
使用 `mode` 指定数据库类型：
- `traditional`：传统模式
- `cdb` / `pdb`：多租户
