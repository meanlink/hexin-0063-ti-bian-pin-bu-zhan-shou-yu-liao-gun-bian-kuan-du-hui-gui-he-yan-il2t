# 剔边 · 拼布展售余料滚边宽度回归核样

青芽拼布义卖组有两个走线台，短余边以往用相同长度的试条，机器偏差和裁斜因素混在表里，试样太长又会吃掉可出摊绲边。后端先计算两机各自的滚边宽度，再判断能否只切短样。按测得宽度确认放料，并分别记扣取试样和正式用料。演示试验和余卷均为合成数据。

```sh
cp .env.example .env
docker compose up -d --build --wait
curl -fsS http://127.0.0.1:18492/health
docker compose exec -T backend python -m scripts.seed_demo
```

网关、直连 API、数据库端口为 18492、19492、17992；接口清单在 `/openapi.json`。Nginx、FastAPI、worker、PostgreSQL 与 Redis 五项均探活，端口、JWT、数据库和 seed 开关在 `.env`。

| 角色 | 演示密码 | 业务动作 |
|---|---|---|
| operator | `operator-hexin-demo` | 登记料单、在匹配机上裁样并测宽 |
| admin | `admin-hexin-demo` | 确认合格样条后按展售任务放料 |
| viewer | `viewer-hexin-demo` | 查询余料、两机偏差、扣料及放料凭证 |

## 工位剧本

1. 08:00，查看 `ROLL-NAR-3`，余边宽 20.5 mm、长 150 cm。
2. 08:12，提交 `BIND-063` 要成品 15 mm，worker 依据 120 条课内记录估计两机随机偏差。
3. 08:20，选择 `MACHINE-A3`；窄料不允许全长试样。错误机位或长度不会扣料。
4. 08:25，裁 18 cm 短条，测得 15.2 mm，合格并扣试条长度。
5. 08:45，尝试放 140 cm 时余卷只有 132 cm，系统保留未放料。按展售需要签出 90 cm，剩 42 cm。

模型为用 REML 拟合方差分量的随机截距线性混合效应回归。固定量有原始宽、进料设置和斜裁，机台的 BLUP 偏差与总体成分分开输出。两机历史各 60 条，当原料比成品目标少于 7 mm 余量或者预计偏差超 1.5 mm 时须用 12–22 cm 短样，成品测量容差 1.2 mm。`/rolls/{code}`、`/stations` 读取设备档案；`/binding-orders` 负责估算、裁样、正式放料。SQL 迁移定义原料、工单、试条和签发。可使用 `backend/requirements.txt` 配置开发，启动 `uvicorn main:app` 与 `python -m core.queue_worker`。许可证见 `LICENSE`。
