# Cost Optimization Report: Food Delivery App

*Billing period:* 2026-11  
*Generated:* 2026-12-18T07:15:44+00:00

## Summary

| Metric | Value |
|---|---|
| Total monthly cost | INR 48,780 |
| Budget | INR 50,000 |
| Budget variance | INR -1,220 |
| Over budget | False |
| Potential savings | INR 21,300 (43.67%) |
| Projected monthly cost | INR 27,480 |

## Overall assessment

The bill of INR 48,780 is just under the INR 50,000 budget, leaving almost no headroom for growth. Networking (CDN and NAT Gateway) and always-on on-demand compute are the biggest levers: moving image delivery to a free CDN allowance, replacing the NAT Gateway, and committing steady EC2 and RDS usage could reduce spend by over 40% without weakening uptime or scalability.

## Cost by service

| Service | Monthly cost |
|---|---:|
| EC2 | INR 13,575 |
| RDS | INR 10,900 |
| CloudFront | INR 7,055 |
| CloudWatch | INR 4,750 |
| NAT Gateway | INR 4,310 |
| EBS | INR 2,365 |
| Elastic Load Balancing | INR 2,110 |
| S3 | INR 1,370 |
| Data Transfer | INR 1,360 |
| Lambda | INR 420 |
| SES | INR 415 |
| Route 53 | INR 150 |

## Recommendations

### 1. Serve images through a free-tier CDN with WebP compression

- **Service:** CloudFront  |  **Type:** free_tier
- **Current cost:** INR 7,055  |  **Potential savings:** INR 5,000
- **Effort:** medium  |  **Risk:** low
- **Cloud providers:** AWS, Cloudflare

500 GB/month of image traffic fits within CloudFront's always-free data transfer allowance or Cloudflare's free CDN plan. Converting images to WebP and setting long cache TTLs further cuts transfer volume.

1. Check the account's CloudFront free allowance and current monthly transfer
2. Convert menu images to WebP/AVIF in the existing Lambda resize function
3. Set Cache-Control max-age of 30 days on immutable image keys
4. Optionally front the bucket with Cloudflare's free plan and compare egress for one month

### 2. Commit steady API servers to a 1-year Compute Savings Plan

- **Service:** EC2  |  **Type:** savings_plan
- **Current cost:** INR 13,575  |  **Potential savings:** INR 3,250
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** AWS, Azure, GCP

The two API instances run 24x7, so on-demand pricing wastes roughly 30%. A 1-year no-upfront Compute Savings Plan (or Azure Reserved VM / GCP committed-use discount) keeps flexibility while cutting the hourly rate.

1. Review 30 days of EC2 usage in Cost Explorer to size the commitment
2. Purchase a 1-year no-upfront Compute Savings Plan covering the baseline hourly spend
3. Track savings-plan utilisation weekly and keep spiky capacity on-demand

### 3. Replace NAT Gateway traffic with VPC endpoints and a NAT instance

- **Service:** NAT Gateway  |  **Type:** architecture
- **Current cost:** INR 4,310  |  **Potential savings:** INR 3,200
- **Effort:** medium  |  **Risk:** medium
- **Cloud providers:** AWS, Azure, GCP, Open Source

Most NAT traffic goes to AWS services and a few external APIs. Gateway VPC endpoints for S3 are free, and a small t4g.nano NAT instance (e.g. the open-source fck-nat AMI) handles the remaining low-volume egress at a fraction of the NAT Gateway hourly and per-GB charges.

1. Enable VPC Flow Logs for a week to see which destinations use the NAT Gateway
2. Add a free S3 gateway endpoint and interface endpoints only where traffic justifies them
3. Launch a t4g.nano NAT instance with auto-recovery and update private route tables
4. Delete the NAT Gateway after verifying payment and maps API calls still work

### 4. Move logs and dashboards to Prometheus, Grafana and Loki

- **Service:** CloudWatch  |  **Type:** open_source
- **Current cost:** INR 4,750  |  **Potential savings:** INR 3,000
- **Effort:** medium  |  **Risk:** low
- **Cloud providers:** Open Source, AWS, Azure, GCP

Logs are kept forever and custom metrics are billed per metric. Setting a 14-day retention and shipping metrics and logs to a self-hosted Prometheus + Grafana + Loki stack (or Grafana Cloud's free tier) keeps uptime monitoring while removing most CloudWatch charges.

1. Set CloudWatch Logs retention to 14 days on all log groups immediately
2. Deploy Prometheus, Grafana and Loki on a small instance or use the Grafana Cloud free tier
3. Recreate uptime checks with Blackbox Exporter and alerts in Alertmanager
4. Remove unused custom metrics and Synthetics canaries from CloudWatch

### 5. Right-size and schedule the API and worker instances

- **Service:** EC2  |  **Type:** right_sizing
- **Current cost:** INR 13,575  |  **Potential savings:** INR 2,700
- **Effort:** medium  |  **Risk:** medium
- **Cloud providers:** AWS, Azure, GCP

The second API server averages 12% CPU and the worker is idle overnight. Moving to Graviton t4g instances in an auto-scaling group with a minimum of one API node, and scheduling the worker, reduces compute hours without affecting peak-time scalability.

1. Rebuild the Node.js AMI for arm64 and load-test on t4g.large
2. Put API servers in an Auto Scaling group (min 1, max 3) behind the existing ALB
3. Scale the worker to zero between 01:00 and 06:00 with a scheduled action
4. Compare p95 latency and CPU after two weeks

### 6. Reserve the PostgreSQL RDS instance for one year

- **Service:** RDS  |  **Type:** reserved_instances
- **Current cost:** INR 10,900  |  **Potential savings:** INR 2,600
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** AWS, Azure, GCP

The Multi-AZ db.t3.medium runs continuously and is required for uptime. A 1-year reserved instance keeps the same high-availability setup at a roughly 30% lower hourly rate; Azure Database for PostgreSQL and Cloud SQL offer equivalent reservations.

1. Confirm the instance class is correctly sized using Performance Insights
2. Purchase a 1-year no-upfront Multi-AZ reserved DB instance for db.t3.medium PostgreSQL
3. Set a calendar reminder to review the reservation before renewal

### 7. Migrate EBS volumes from gp2 to gp3 and remove unused space

- **Service:** EBS  |  **Type:** optimization
- **Current cost:** INR 2,365  |  **Potential savings:** INR 600
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** AWS

gp3 volumes cost about 20% less than gp2 for the same size with better baseline performance, and the worker's oversized data volume can be shrunk when it is rebuilt.

1. Snapshot all volumes
2. Modify each volume type from gp2 to gp3 in place (no downtime)
3. Rebuild the worker with a smaller root volume during the Graviton migration

### 8. Cache API responses at the CDN to cut EC2 egress

- **Service:** Data Transfer  |  **Type:** caching
- **Current cost:** INR 1,360  |  **Potential savings:** INR 500
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** AWS, GCP, Cloudflare

Menus and restaurant listings change rarely but are served straight from EC2. Caching these GET endpoints at the CDN for a few minutes moves egress to the cheaper CDN path and lowers API load.

1. Identify cacheable GET endpoints (menus, restaurant lists)
2. Add Cache-Control headers with a 5-minute TTL and route them through the CDN
3. Monitor cache hit ratio and EC2 data-transfer-out for a month

### 9. Enable S3 Intelligent-Tiering for menu images

- **Service:** S3  |  **Type:** storage_tiering
- **Current cost:** INR 1,370  |  **Potential savings:** INR 450
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** AWS, GCP, Azure

Most dish images are rarely fetched after the first weeks. Intelligent-Tiering (or GCS Autoclass / Azure Blob cool tier) moves cold objects automatically without retrieval fees, and WebP conversion shrinks the stored volume.

1. Add a lifecycle rule transitioning objects older than 30 days to Intelligent-Tiering
2. Delete orphaned originals once WebP versions exist
3. Review storage-class metrics in S3 Storage Lens monthly
