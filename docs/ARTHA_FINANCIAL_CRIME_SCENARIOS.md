# ARTHA Financial Crime Scenarios (Pilot Simulation)

- **Scenario A (Mule Account Activity)**: 3 baseline retail debits + 3 rapid late-night IMPS/UPI credits from unrelated sources + 4 rapid outward UPI transfers to `mule_collector_99@okhdfcbank`.
- **Scenario B (Layered Money Trail)**: 2 baseline debits + INR 120,000 NEFT inbound (`shell_hop_alpha`) -> split outbound (`shell_hop_beta`, `shell_hop_gamma`) -> circular return leg -> 3 consolidation transfers to `shared_sink_77@okaxis`.
- **Scenario C (Account Takeover Indicators)**: 4 normal daytime transactions + synthetic `FAILED_LOGIN_BURST` / `LOGIN_NEW_DEVICE` markers + 4 late-night (03:05–03:14 IST) rapid drains.
- **Scenario D (Merchant & Payment Anomalies)**: 3 normal retail payments + 5 rapid near-threshold (INR 48,500–49,800) transfers to `merchant_shell_90@okaxis`.
- **Scenario E (Benign Activity)**: 10 ordinary transactions (salary NEFT, rent, kirana, fuel, utility, SIP, pharmacy, broadband, apparel, groceries) verifying zero false positives.
