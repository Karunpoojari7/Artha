import 'package:material_ui/material_ui.dart';
import '../core/theme.dart';

class StatusBadge extends StatelessWidget {
  final String value;
  const StatusBadge({super.key, required this.value});

  @override
  Widget build(BuildContext context) {
    final upper = value.toUpperCase();
    Color bg = const Color(0xFFF1F5F9);
    Color fg = const Color(0xFF334155);
    if (upper == 'CRITICAL' ||
        upper == 'ESCALATED' ||
        upper == 'DEBIT' ||
        upper == 'HIGHLY_ANOMALOUS') {
      bg = const Color(0xFFFEF2F2);
      fg = const Color(0xFF991B1B);
    } else if (upper == 'HIGH' ||
        upper == 'REOPENED' ||
        upper == 'IN_REVIEW' ||
        upper == 'ANOMALOUS' ||
        upper == 'STALE') {
      bg = const Color(0xFFFFF7ED);
      fg = const Color(0xFF9A3412);
    } else if (upper == 'MEDIUM' || upper == 'IN_PROGRESS') {
      bg = const Color(0xFFFFFBEB);
      fg = const Color(0xFF92400E);
    } else if (upper == 'RESOLVED' ||
        upper == 'ACTIVE' ||
        upper == 'CREDIT' ||
        upper == 'NORMAL' ||
        upper == 'READY') {
      bg = const Color(0xFFECFDF5);
      fg = const Color(0xFF065F46);
    } else if (upper == 'NEW' ||
        upper == 'OPEN' ||
        upper == 'BUILDING' ||
        upper == 'INSUFFICIENT_DATA') {
      bg = const Color(0xFFEFF6FF);
      fg = const Color(0xFF0B3D91);
    }

    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: bg,
        borderRadius: BorderRadius.circular(6),
      ),
      child: Text(
        value,
        style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600, color: fg),
      ),
    );
  }
}

class MetricCard extends StatelessWidget {
  final String title;
  final String value;
  final String? subtitle;

  const MetricCard({
    super.key,
    required this.title,
    required this.value,
    this.subtitle,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              title.toUpperCase(),
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w600,
                color: ArthaColors.textSecondary,
                letterSpacing: 0.5,
              ),
            ),
            const SizedBox(height: 6),
            Text(
              value,
              style: const TextStyle(
                fontSize: 22,
                fontWeight: FontWeight.w700,
                color: ArthaColors.textPrimary,
              ),
            ),
            if (subtitle != null) ...[
              const SizedBox(height: 4),
              Text(
                subtitle!,
                style: const TextStyle(
                  fontSize: 11,
                  color: ArthaColors.textSecondary,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class LoadingPanel extends StatelessWidget {
  final String message;
  const LoadingPanel({super.key, this.message = 'Loading ARTHA data...'});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const CircularProgressIndicator(strokeWidth: 2.5),
            const SizedBox(height: 12),
            Text(message, style: const TextStyle(color: ArthaColors.textSecondary)),
          ],
        ),
      ),
    );
  }
}

class ErrorPanel extends StatelessWidget {
  final String message;
  final VoidCallback? onRetry;
  const ErrorPanel({super.key, required this.message, this.onRetry});

  @override
  Widget build(BuildContext context) {
    return Card(
      color: const Color(0xFFFEF2F2),
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            const Row(
              children: [
                Icon(Icons.warning_amber_rounded, color: ArthaColors.danger, size: 18),
                SizedBox(width: 8),
                Text(
                  'Unable to load data',
                  style: TextStyle(fontWeight: FontWeight.w600, color: ArthaColors.danger),
                ),
              ],
            ),
            const SizedBox(height: 6),
            Text(message, style: const TextStyle(fontSize: 12, color: Color(0xFF7F1D1D))),
            if (onRetry != null) ...[
              const SizedBox(height: 10),
              OutlinedButton(onPressed: onRetry, child: const Text('Retry')),
            ],
          ],
        ),
      ),
    );
  }
}

class EmptyPanel extends StatelessWidget {
  final String title;
  final String? subtitle;
  const EmptyPanel({super.key, required this.title, this.subtitle});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Icon(Icons.inbox_outlined, size: 36, color: ArthaColors.textSecondary),
            const SizedBox(height: 8),
            Text(title, style: const TextStyle(fontWeight: FontWeight.w600)),
            if (subtitle != null) ...[
              const SizedBox(height: 4),
              Text(
                subtitle!,
                textAlign: TextAlign.center,
                style: const TextStyle(fontSize: 12, color: ArthaColors.textSecondary),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

Future<bool> confirmActionDialog(
  BuildContext context, {
  required String title,
  required String body,
  String confirmLabel = 'Confirm',
}) async {
  final res = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(title, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600)),
      content: Text(body, style: const TextStyle(fontSize: 13)),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
        FilledButton(onPressed: () => Navigator.pop(ctx, true), child: Text(confirmLabel)),
      ],
    ),
  );
  return res ?? false;
}
