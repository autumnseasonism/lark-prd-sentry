# 积分商城退款功能 - 技术方案

> 关联 PRD：积分商城退款功能 PRD v1
> 作者：后端-Tom
> 状态：评审中

## 1. 架构

退款服务采用单实例部署，MySQL 单写。所有退款请求经由负载均衡器路由到单个应用实例。

## 2. 接口设计

### 2.1 发起退款
POST /api/refund/create
- Request: order_id, refund_reason
- Response: refund_id, status

### 2.2 审核退款
POST /api/refund/approve
- Request: refund_id, approver_id, action
- Response: status

## 3. 数据模型

refund 表：
- refund_id (PK)
- order_id
- amount
- status (pending / approved / rejected / completed)
- created_at
- updated_at

## 4. 依赖

- 支付网关 SDK v2
- 积分中心服务

## 5. 已知限制

- 单实例吞吐量：约 500 单/分钟
- 无降级方案
