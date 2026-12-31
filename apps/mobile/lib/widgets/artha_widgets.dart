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
            FittedBox(
              fit: BoxFit.scaleDown,
              alignment: Alignment.centerLeft,
              child: Text(
                value,
                maxLines: 1,
                style: const TextStyle(
                  fontSize: 20,
                  fontWeight: FontWeight.w700,
                  color: ArthaColors.textPrimary,
                ),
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

class ArthaSectionHeader extends StatelessWidget {
  final String title;
  final String? subtitle;
  final Widget? trailing;

  const ArthaSectionHeader({
    super.key,
    required this.title,
    this.subtitle,
    this.trailing,
  });

  @override
  Widget build(BuildContext context) {
    return Row(
      crossAxisAlignment: CrossAxisAlignment.center,
      children: [
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                title,
                style: const TextStyle(
                  fontSize: 14,
                  fontWeight: FontWeight.w800,
                  color: ArthaColors.textPrimary,
                ),
              ),
              if (subtitle != null) ...[
                const SizedBox(height: 2),
                Text(
                  subtitle!,
                  style: const TextStyle(
                    fontSize: 11.5,
                    color: ArthaColors.textSecondary,
                  ),
                ),
              ],
            ],
          ),
        ),
        ?trailing,
      ],
    );
  }
}

class ArthaInfoCard extends StatelessWidget {
  final Widget child;
  final EdgeInsetsGeometry padding;

  const ArthaInfoCard({
    super.key,
    required this.child,
    this.padding = const EdgeInsets.all(14),
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      width: double.infinity,
      padding: padding,
      decoration: BoxDecoration(
        color: ArthaColors.backgroundSupporting,
        borderRadius: BorderRadius.circular(ArthaRadii.card),
        border: Border.all(color: ArthaColors.border),
      ),
      child: child,
    );
  }
}

class ArthaQuickActionCard extends StatelessWidget {
  final IconData icon;
  final String label;
  final VoidCallback onTap;
  final int badgeCount;
  final bool prominent;

  const ArthaQuickActionCard({
    super.key,
    required this.icon,
    required this.label,
    required this.onTap,
    this.badgeCount = 0,
    this.prominent = false,
  });

  @override
  Widget build(BuildContext context) {
    return InkWell(
      borderRadius: BorderRadius.circular(ArthaRadii.card),
      onTap: onTap,
      child: Container(
        padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 6),
        decoration: BoxDecoration(
          color: prominent ? const Color(0xFFF7FBFF) : ArthaColors.surface,
          borderRadius: BorderRadius.circular(ArthaRadii.card),
          border: Border.all(
            color: prominent
                ? ArthaColors.secondary.withValues(alpha: 0.45)
                : ArthaColors.border,
          ),
        ),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Stack(
              clipBehavior: Clip.none,
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(
                    color: prominent ? ArthaColors.navy : ArthaColors.background,
                    borderRadius: BorderRadius.circular(ArthaRadii.chip),
                  ),
                  child: Icon(
                    icon,
                    size: 19,
                    color: prominent ? Colors.white : ArthaColors.secondary,
                  ),
                ),
                if (badgeCount > 0)
                  Positioned(
                    right: -4,
                    top: -4,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 1),
                      decoration: BoxDecoration(
                        color: ArthaColors.danger,
                        borderRadius: BorderRadius.circular(10),
                      ),
                      child: Text(
                        '$badgeCount',
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 9,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                  ),
              ],
            ),
            const SizedBox(height: 6),
            Text(
              label,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w700,
                color: ArthaColors.textPrimary,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class ArthaTransactionTile extends StatelessWidget {
  final String amountText;
  final String title;
  final String timestamp;
  final String status;
  final bool isCredit;
  final VoidCallback? onTap;

  const ArthaTransactionTile({
    super.key,
    required this.amountText,
    required this.title,
    required this.timestamp,
    required this.status,
    required this.isCredit,
    this.onTap,
  });

  @override
  Widget build(BuildContext context) {
    return Card(
      margin: const EdgeInsets.only(bottom: 10),
      child: ListTile(
        contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 4),
        leading: CircleAvatar(
          backgroundColor: ArthaColors.background,
          child: Icon(
            isCredit ? Icons.south_west : Icons.north_east,
            color: ArthaColors.navy,
            size: 18,
          ),
        ),
        title: Text(
          '$amountText · $title',
          maxLines: 1,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
            fontWeight: FontWeight.w700,
            fontSize: 13,
            color: ArthaColors.textPrimary,
          ),
        ),
        subtitle: Text(
          timestamp,
          style: const TextStyle(fontSize: 11, color: ArthaColors.textSecondary),
        ),
        trailing: StatusBadge(value: status),
        onTap: onTap,
      ),
    );
  }
}
