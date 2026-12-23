import 'package:intl/intl.dart';

final NumberFormat _inrFormat = NumberFormat.currency(
  locale: 'en_IN',
  symbol: '₹',
  decimalDigits: 2,
);

/// Converts integer paise (`amount_minor`) into formatted INR without float business math.
String formatPaiseToInr(int amountMinor) {
  final sign = amountMinor < 0 ? '-' : '';
  final absMinor = amountMinor.abs();
  final rupees = absMinor ~/ 100;
  final paise = absMinor % 100;
  final value = double.parse('$rupees.${paise.toString().padLeft(2, '0')}');
  return '$sign${_inrFormat.format(value)}';
}

String formatTimestamp(String? iso) {
  if (iso == null || iso.isEmpty) return '—';
  final parsed = DateTime.tryParse(iso);
  if (parsed == null) return iso;
  return DateFormat('dd MMM yyyy, HH:mm').format(parsed.toLocal());
}
