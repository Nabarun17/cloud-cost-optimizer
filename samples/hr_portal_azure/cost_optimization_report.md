# Cost Optimization Report: Employee Onboarding Portal

*Billing period:* 2026-11  
*Generated:* 2026-12-18T07:16:46+00:00

## Summary

| Metric | Value |
|---|---|
| Total monthly cost | INR 19,915 |
| Budget | INR 15,000 |
| Budget variance | INR 4,915 |
| Over budget | True |
| Potential savings | INR 10,250 (51.47%) |
| Projected monthly cost | INR 9,665 |

## Overall assessment

The portal costs INR 19,915 per month, about 33% over the INR 15,000 budget. Most of the overrun comes from fixed platform fees (Windows App Service, Front Door) and an always-on jumpbox; moving to a Linux plan, a free CDN/WAF tier and scheduled admin access would bring the bill well under budget while keeping security and 7-year retention intact.

## Cost by service

| Service | Monthly cost |
|---|---:|
| App Service | INR 6,060 |
| Azure SQL Database | INR 2,910 |
| Azure Front Door | INR 2,905 |
| Virtual Machines | INR 2,520 |
| Log Analytics | INR 1,830 |
| Blob Storage | INR 850 |
| Managed Disks | INR 850 |
| Static Web Apps | INR 750 |
| Bandwidth | INR 560 |
| Application Insights | INR 350 |
| Azure Functions | INR 180 |
| Azure DNS | INR 90 |
| Key Vault | INR 60 |

## Recommendations

### 1. Move the API to a Linux App Service plan sized for the load

- **Service:** App Service  |  **Type:** right_sizing
- **Current cost:** INR 6,060  |  **Potential savings:** INR 2,900
- **Effort:** medium  |  **Risk:** low
- **Cloud providers:** Azure, AWS, GCP

ASP.NET Core runs natively on Linux, where App Service plans are considerably cheaper than Windows. A Premium v3 P0v3 Linux plan gives more memory than S1 Windows for 2,000 users at roughly half the price, and keeps deployment slots for safe releases.

1. Confirm the API has no Windows-only dependencies and build a linux-x64 container or zip package
2. Create a P0v3 Linux plan and deploy the API to a staging slot
3. Run a load test simulating peak onboarding hours
4. Swap traffic to the Linux plan and delete the S1 Windows plan

### 2. Replace Azure Front Door with Cloudflare's free plan

- **Service:** Azure Front Door  |  **Type:** free_tier
- **Current cost:** INR 2,905  |  **Potential savings:** INR 2,600
- **Effort:** medium  |  **Risk:** medium
- **Cloud providers:** Cloudflare, Azure

For a single-region portal with modest traffic, the Front Door Standard base fee dominates the bill. Cloudflare's free plan provides TLS, DDoS protection, caching and basic WAF managed rules; keep App Service access restrictions so only Cloudflare IPs can reach the origin.

1. Move the portal's DNS zone to Cloudflare and enable proxying for the app hostnames
2. Turn on the free managed WAF rules and 'Always use HTTPS'
3. Restrict App Service inbound traffic to Cloudflare IP ranges
4. Remove Azure Front Door after a week of verified traffic

### 3. Auto-shutdown the admin jumpbox outside working hours

- **Service:** Virtual Machines  |  **Type:** scheduling
- **Current cost:** INR 2,520  |  **Potential savings:** INR 2,200
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** Azure, AWS, GCP

The jumpbox is used about five hours a week but billed 730 hours a month. Deallocating it on a schedule and starting it on demand (or replacing it with just-in-time access) removes almost all of its compute cost; AWS Instance Scheduler and GCP instance schedules offer the same pattern.

1. Enable the VM auto-shutdown policy at 19:00 IST daily
2. Give admins a Start VM runbook or just-in-time VM access in Defender for Cloud
3. Review sign-in logs after a month and delete the VM if it is rarely needed

### 4. Cut log ingestion and move debug logs to Grafana Loki

- **Service:** Log Analytics  |  **Type:** open_source
- **Current cost:** INR 1,830  |  **Potential savings:** INR 1,300
- **Effort:** medium  |  **Risk:** low
- **Cloud providers:** Open Source, Azure, GCP

Debug-level application logs are ingested into Log Analytics at pay-as-you-go rates. Lowering the production log level, enabling sampling in Application Insights and sending verbose logs to a self-hosted Grafana Loki (or Grafana Cloud free tier) keeps troubleshooting data at far lower cost.

1. Set the production minimum log level to Information and enable adaptive sampling
2. Apply a daily ingestion cap with an alert at 80%
3. Ship debug logs to Grafana Loki via OpenTelemetry for short-term troubleshooting
4. Switch rarely queried tables to the Basic Logs plan

### 5. Downgrade the jumpbox disk to Standard SSD

- **Service:** Managed Disks  |  **Type:** optimization
- **Current cost:** INR 850  |  **Potential savings:** INR 550
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** Azure, AWS

A Premium SSD is unnecessary for an occasionally used admin VM. A Standard SSD E6 disk costs about a third as much and is still billed while the VM is deallocated, so the saving compounds with the shutdown schedule.

1. Deallocate the jumpbox
2. Change the OS disk SKU from Premium SSD to Standard SSD
3. Start the VM and verify boot and admin tools

### 6. Tier compliance documents to Cool and Archive storage

- **Service:** Blob Storage  |  **Type:** storage_tiering
- **Current cost:** INR 850  |  **Potential savings:** INR 450
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** Azure, AWS, GCP

Documents must be kept for seven years but are rarely read after onboarding. A lifecycle policy moving blobs to Cool after 30 days and Archive after 180 days meets the retention requirement at a fraction of Hot-tier cost; S3 Glacier and GCS Archive are the AWS and GCP equivalents.

1. Add a lifecycle rule: Cool after 30 days, Archive after 180 days, delete after 7 years
2. Enable a time-based immutability policy for compliance
3. Document the rehydration process and expected retrieval time for HR auditors

### 7. Reduce long-term SQL backup frequency

- **Service:** Azure SQL Database  |  **Type:** optimization
- **Current cost:** INR 2,910  |  **Potential savings:** INR 250
- **Effort:** low  |  **Risk:** low
- **Cloud providers:** Azure

Weekly long-term retention backups are kept on top of the built-in point-in-time restore. Monthly and yearly LTR backups satisfy most compliance policies and reduce backup storage charges.

1. Confirm the required backup cadence with the compliance team
2. Change the LTR policy to monthly backups for 12 months and yearly backups for 7 years
3. Verify a test restore from the new LTR backups
