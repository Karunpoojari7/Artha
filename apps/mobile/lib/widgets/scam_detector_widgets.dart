import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';

String formatRiskLevelLabel(String rawLevel) {
  switch (rawLevel.toLowerCase()) {
    case 'critical':
      return 'CRITICAL RISK';
    case 'high':
      return 'HIGH RISK';
    case 'medium':
      return 'MEDIUM RISK';
    case 'inconclusive':
      return 'INCONCLUSIVE';
    case 'low':
      return 'NO KNOWN INDICATORS';
    default:
      return rawLevel.toUpperCase();
  }
}

Color riskLevelColor(String rawLevel) {
  switch (rawLevel.toLowerCase()) {
    case 'critical':
    case 'high':
      return ArthaColors.danger;
    case 'medium':
    case 'inconclusive':
      return ArthaColors.warning;
    default:
      return ArthaColors.primary;
  }
}

Color riskLevelBgColor(String rawLevel) {
  switch (rawLevel.toLowerCase()) {
    case 'critical':
    case 'high':
      return const Color(0xFFFDF0F1);
    case 'medium':
    case 'inconclusive':
      return const Color(0xFFFEF7EB);
    default:
      return const Color(0xFFEEF5FC);
  }
}

class RiskBadgePill extends StatelessWidget {
  final String riskLevel;
  const RiskBadgePill({super.key, required this.riskLevel});

  @override
  Widget build(BuildContext context) {
    final fg = riskLevelColor(riskLevel);
    final bg = riskLevelBgColor(riskLevel);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: fg.withValues(alpha: 0.35)),
      ),
      child: Text(
        formatRiskLevelLabel(riskLevel),
        style: TextStyle(
          color: fg,
          fontSize: 10,
          fontWeight: FontWeight.w700,
          letterSpacing: 0.3,
        ),
      ),
    );
  }
}

class RiskScoreBar extends StatelessWidget {
  final int score;
  final String riskLevel;
  const RiskScoreBar({super.key, required this.score, required this.riskLevel});

  @override
  Widget build(BuildContext context) {
    final clamped = score.clamp(0, 100);
    final color = riskLevelColor(riskLevel);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Text(
              'Risk Score',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: ArthaColors.textSecondary,
              ),
            ),
            const SizedBox(width: 4),
            const Icon(Icons.info_outline, size: 14, color: ArthaColors.textSecondary),
          ],
        ),
        const SizedBox(height: 4),
        Row(
          crossAxisAlignment: CrossAxisAlignment.baseline,
          textBaseline: TextBaseline.alphabetic,
          children: [
            Text(
              '$clamped',
              style: const TextStyle(
                fontSize: 28,
                fontWeight: FontWeight.w800,
                color: ArthaColors.navy,
              ),
            ),
            const SizedBox(width: 4),
            const Text(
              '/ 100',
              style: TextStyle(
                fontSize: 14,
                fontWeight: FontWeight.w600,
                color: ArthaColors.textSecondary,
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        ClipRRect(
          borderRadius: BorderRadius.circular(8),
          child: LinearProgressIndicator(
            value: clamped / 100.0,
            minHeight: 8,
            backgroundColor: const Color(0xFFE2E8F0),
            valueColor: AlwaysStoppedAnimation<Color>(color),
          ),
        ),
      ],
    );
  }
}

class ExpandableIndicatorCard extends StatefulWidget {
  final Map<String, dynamic> indicator;
  const ExpandableIndicatorCard({super.key, required this.indicator});

  @override
  State<ExpandableIndicatorCard> createState() => _ExpandableIndicatorCardState();
}

class _ExpandableIndicatorCardState extends State<ExpandableIndicatorCard> {
  bool _expanded = false;

  IconData _pickIcon(String code, String category) {
    final s = '$code $category'.toLowerCase();
    if (s.contains('url') || s.contains('link') || s.contains('domain')) {
      return Icons.link;
    }
    if (s.contains('bank') || s.contains('kyc') || s.contains('upi')) {
      return Icons.account_balance_outlined;
    }
    if (s.contains('urgency') || s.contains('pressure')) {
      return Icons.bolt;
    }
    return Icons.warning_amber_rounded;
  }

  @override
  Widget build(BuildContext context) {
    final title = widget.indicator['title']?.toString() ?? 'Detected Indicator';
    final evidence = widget.indicator['evidence']?.toString() ?? '';
    final code = widget.indicator['code']?.toString() ?? '';
    final category = widget.indicator['category']?.toString() ?? '';
    final severity = widget.indicator['severity']?.toString() ?? 'medium';

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: InkWell(
        borderRadius: BorderRadius.circular(14),
        onTap: () => setState(() => _expanded = !_expanded),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      color: const Color(0xFFFDF0F1),
                      borderRadius: BorderRadius.circular(10),
                    ),
                    child: Icon(
                      _pickIcon(code, category),
                      size: 18,
                      color: ArthaColors.danger,
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          title,
                          style: const TextStyle(
                            fontSize: 13,
                            fontWeight: FontWeight.w700,
                            color: ArthaColors.navy,
                          ),
                        ),
                        if (evidence.isNotEmpty) ...[
                          const SizedBox(height: 2),
                          Text(
                            evidence,
                            maxLines: _expanded ? null : 2,
                            overflow: _expanded ? null : TextOverflow.ellipsis,
                            style: const TextStyle(
                              fontSize: 11,
                              color: ArthaColors.textSecondary,
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                  Icon(
                    _expanded ? Icons.expand_less : Icons.chevron_right,
                    color: ArthaColors.textSecondary,
                  ),
                ],
              ),
              if (_expanded) ...[
                const Divider(height: 16),
                Wrap(
                  spacing: 12,
                  runSpacing: 4,
                  children: [
                    Text(
                      'Rule: $code',
                      style: const TextStyle(fontSize: 11, color: ArthaColors.textSecondary),
                    ),
                    Text(
                      'Severity: ${severity.toUpperCase()}',
                      style: const TextStyle(fontSize: 11, color: ArthaColors.textSecondary),
                    ),
                    Text(
                      'Category: $category',
                      style: const TextStyle(fontSize: 11, color: ArthaColors.textSecondary),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class RecommendedActionBox extends StatelessWidget {
  final List<dynamic> actions;
  final String riskLevel;
  const RecommendedActionBox({
    super.key,
    required this.actions,
    required this.riskLevel,
  });

  @override
  Widget build(BuildContext context) {
    final isElevated =
        riskLevel.toLowerCase() == 'high' || riskLevel.toLowerCase() == 'critical';

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: const Color(0xFFE8F8F5),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFA3E4D7)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Row(
            children: [
              CircleAvatar(
                radius: 13,
                backgroundColor: ArthaColors.success,
                child: Icon(Icons.verified_user_outlined, size: 15, color: Colors.white),
              ),
              SizedBox(width: 8),
              Text(
                'Our Recommendation',
                style: TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w700,
                  color: ArthaColors.navy,
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          ...actions.map((act) {
            final m = act as Map<String, dynamic>;
            return Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Icon(Icons.check_circle, size: 16, color: ArthaColors.success),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          m['label']?.toString() ?? '',
                          style: const TextStyle(
                            fontSize: 12,
                            fontWeight: FontWeight.w700,
                            color: ArthaColors.navy,
                          ),
                        ),
                        if ((m['details']?.toString() ?? '').isNotEmpty)
                          Text(
                            m['details'].toString(),
                            style: const TextStyle(
                              fontSize: 11,
                              color: ArthaColors.textSecondary,
                            ),
                          ),
                      ],
                    ),
                  ),
                ],
              ),
            );
          }),
          if (isElevated)
            const Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(Icons.check_circle, size: 16, color: ArthaColors.success),
                SizedBox(width: 8),
                Expanded(
                  child: Text(
                    'Report suspicious financial activity to Cyber Crime Helpline (1930) or cybercrime.gov.in.',
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w600,
                      color: ArthaColors.navy,
                    ),
                  ),
                ),
              ],
            ),
        ],
      ),
    );
  }
}
