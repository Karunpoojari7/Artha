import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../core/auth_controller.dart';
import '../core/theme.dart';
import '../widgets/scam_detector_widgets.dart';

class ScamResultScreen extends StatefulWidget {
  final AuthController auth;
  final Map<String, dynamic> result;

  const ScamResultScreen({
    super.key,
    required this.auth,
    required this.result,
  });

  @override
  State<ScamResultScreen> createState() => _ScamResultScreenState();
}

class _ScamResultScreenState extends State<ScamResultScreen> {
  String? _feedbackStatus;
  String? _feedbackError;
  bool _sendingFeedback = false;

  Future<void> _sendFeedback(String label) async {
    final token = widget.auth.accessToken;
    final scanId = widget.result['scan_id']?.toString();
    if (token == null || scanId == null || _sendingFeedback) return;
    setState(() {
      _sendingFeedback = true;
      _feedbackError = null;
    });
    try {
      await widget.auth.api.request(
        '/scam-analysis/feedback',
        method: 'POST',
        token: token,
        body: {'scan_id': scanId, 'label': label},
      );
      if (!mounted) return;
      setState(() {
        _feedbackStatus = 'Feedback recorded (${label.replaceAll('_', ' ')})';
        _sendingFeedback = false;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _feedbackError = 'Unable to submit feedback right now.';
        _sendingFeedback = false;
      });
    }
  }

  Future<void> _shareSafeSummary() async {
    final level = formatRiskLevelLabel((widget.result['risk_level'] ?? '').toString());
    final score = widget.result['risk_score']?.toString() ?? '0';
    final summary = widget.result['summary_explanation']?.toString() ?? '';
    final text = 'ARTHA Model 1 Scan Result: $level (Score: $score/100)\n$summary';
    await Clipboard.setData(ClipboardData(text: text));
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('Redacted scan summary copied to clipboard.')),
    );
  }

  String _headline(String rawLevel, String uncertaintyState) {
    if (uncertaintyState == 'insufficient_evidence' || rawLevel == 'inconclusive') {
      return 'Inconclusive Result';
    }
    if (rawLevel == 'critical' || rawLevel == 'high') {
      return 'Potential Scam Detected';
    }
    if (rawLevel == 'medium') {
      return 'Suspicious Indicators Found';
    }
    return 'No Known Indicators';
  }

  @override
  Widget build(BuildContext context) {
    final rawLevel = (widget.result['risk_level'] ?? 'inconclusive').toString().toLowerCase();
    final uncertaintyState = (widget.result['uncertainty_state'] ?? '').toString();
    final riskScore = (widget.result['risk_score'] as num?)?.toInt() ?? 0;
    final summary = widget.result['summary_explanation']?.toString() ?? '';
    final uncertaintyStatement = widget.result['uncertainty_statement']?.toString() ?? '';
    final indicators = (widget.result['indicators'] as List<dynamic>?) ?? const [];
    final actions = (widget.result['recommended_actions'] as List<dynamic>?) ?? const [];

    final bannerBg = riskLevelBgColor(rawLevel);
    final bannerFg = riskLevelColor(rawLevel);

    return Scaffold(
      backgroundColor: ArthaColors.background,
      appBar: AppBar(
        title: const Text('Scan Result', style: TextStyle(fontWeight: FontWeight.w700)),
        actions: [
          IconButton(
            icon: const Icon(Icons.share_outlined),
            tooltip: 'Copy safe summary',
            onPressed: _shareSafeSummary,
          ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          // Risk Summary Banner
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: bannerBg,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: bannerFg.withValues(alpha: 0.3)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    CircleAvatar(
                      radius: 20,
                      backgroundColor: bannerFg,
                      child: const Icon(Icons.shield_outlined, color: Colors.white, size: 22),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            _headline(rawLevel, uncertaintyState),
                            style: TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w800,
                              color: bannerFg,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            summary,
                            style: const TextStyle(fontSize: 12, color: ArthaColors.navy),
                          ),
                        ],
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Wrap(
                  spacing: 8,
                  runSpacing: 6,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    RiskBadgePill(riskLevel: rawLevel),
                    if ((widget.result['classification']?.toString() ?? '').isNotEmpty)
                      Container(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: ArthaColors.border),
                        ),
                        child: Text(
                          widget.result['classification'].toString(),
                          style: const TextStyle(
                            fontSize: 10,
                            fontWeight: FontWeight.w700,
                            color: ArthaColors.navy,
                          ),
                        ),
                      ),
                  ],
                ),
              ],
            ),
          ),

          const SizedBox(height: 12),

          // Risk Score Card
          Card(
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: RiskScoreBar(score: riskScore, riskLevel: rawLevel),
            ),
          ),

          if (uncertaintyStatement.isNotEmpty) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: ArthaColors.surface,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: ArthaColors.border),
              ),
              child: Text(
                'Limitations: $uncertaintyStatement',
                style: const TextStyle(fontSize: 11, color: ArthaColors.textSecondary),
              ),
            ),
          ],

          const SizedBox(height: 16),
          Text(
            'Detected Indicators (${indicators.length})',
            style: const TextStyle(
              fontSize: 14,
              fontWeight: FontWeight.w700,
              color: ArthaColors.navy,
            ),
          ),
          const SizedBox(height: 8),
          if (indicators.isEmpty)
            const Card(
              child: Padding(
                padding: EdgeInsets.all(14),
                child: Text(
                  'No deterministic scam indicators matched. Verify independently before acting.',
                  style: TextStyle(fontSize: 12, color: ArthaColors.textSecondary),
                ),
              ),
            )
          else
            ...indicators.map(
              (ind) => ExpandableIndicatorCard(indicator: ind as Map<String, dynamic>),
            ),

          const SizedBox(height: 12),
          RecommendedActionBox(actions: actions, riskLevel: rawLevel),

          const SizedBox(height: 16),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Was this assessment accurate?',
                    style: TextStyle(
                      fontSize: 12,
                      fontWeight: FontWeight.w600,
                      color: ArthaColors.navy,
                    ),
                  ),
                  const SizedBox(height: 10),
                  Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      OutlinedButton.icon(
                        onPressed: _sendingFeedback ? null : () => _sendFeedback('confirmed_scam'),
                        icon: const Icon(Icons.thumb_up_outlined, size: 16),
                        label: const Text('Confirm Scam'),
                      ),
                      OutlinedButton.icon(
                        onPressed: _sendingFeedback ? null : () => _sendFeedback('false_positive'),
                        icon: const Icon(Icons.thumb_down_outlined, size: 16),
                        label: const Text('False Positive'),
                      ),
                    ],
                  ),
                  if (_feedbackStatus != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      _feedbackStatus!,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: ArthaColors.success,
                      ),
                    ),
                  ],
                  if (_feedbackError != null) ...[
                    const SizedBox(height: 8),
                    Text(
                      _feedbackError!,
                      style: const TextStyle(fontSize: 12, color: ArthaColors.danger),
                    ),
                  ],
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
