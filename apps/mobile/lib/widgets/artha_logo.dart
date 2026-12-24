import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';

class ArthaLogo extends StatelessWidget {
  final double size;
  final bool darkBackground;
  final bool showWordmark;

  const ArthaLogo({
    super.key,
    this.size = 64,
    this.darkBackground = false,
    this.showWordmark = true,
  });

  @override
  Widget build(BuildContext context) {
    final wordColor = darkBackground ? Colors.white : ArthaColors.primary;
    final subColor =
        darkBackground ? const Color(0xFFCFE9FF) : ArthaColors.textPrimary;

    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          width: size,
          height: size * (110 / 120),
          child: CustomPaint(
            painter: _ArthaLogoPainter(darkBackground: darkBackground),
          ),
        ),
        if (showWordmark) ...[
          const SizedBox(height: 12),
          Text(
            'ARTHA',
            style: TextStyle(
              color: wordColor,
              fontSize: size * 0.42,
              fontWeight: FontWeight.w800,
              letterSpacing: 6,
            ),
          ),
          const SizedBox(height: 4),
          Text(
            'FINANCIAL CRIME INTELLIGENCE',
            style: TextStyle(
              color: subColor,
              fontSize: 10.5,
              fontWeight: FontWeight.w600,
              letterSpacing: 2.0,
            ),
          ),
        ],
      ],
    );
  }
}

class _ArthaLogoPainter extends CustomPainter {
  final bool darkBackground;

  const _ArthaLogoPainter({required this.darkBackground});

  @override
  void paint(Canvas canvas, Size size) {
    final sx = size.width / 120.0;
    final sy = size.height / 110.0;
    canvas.save();
    canvas.scale(sx, sy);

    final obGrad = const LinearGradient(
      begin: Alignment.bottomLeft,
      end: Alignment.topRight,
      colors: [ArthaColors.primary, ArthaColors.secondary, ArthaColors.accent],
      stops: [0.0, 0.6, 1.0],
    ).createShader(const Rect.fromLTWH(10, 10, 100, 90));

    // Outer A silhouette
    final aPath = Path()
      ..moveTo(52, 10)
      ..lineTo(68, 10)
      ..lineTo(102, 96)
      ..lineTo(79, 96)
      ..lineTo(71, 76)
      ..lineTo(40, 76)
      ..lineTo(31, 96)
      ..lineTo(16, 96)
      ..close();
    canvas.drawPath(aPath, Paint()..shader = obGrad);

    // Inner apex cutout
    final cutout = Path()
      ..moveTo(60, 31)
      ..lineTo(46, 66)
      ..lineTo(74, 66)
      ..close();
    canvas.drawPath(
      cutout,
      Paint()..color = darkBackground ? ArthaColors.primary : Colors.white,
    );

    // Ascending 3-node financial line chart inside A
    final lineColor = darkBackground ? ArthaColors.accent : ArthaColors.primary;
    final linePaint = Paint()
      ..color = lineColor
      ..strokeWidth = 4.0
      ..strokeCap = StrokeCap.round
      ..strokeJoin = StrokeJoin.round
      ..style = PaintingStyle.stroke;

    final chartPath = Path()
      ..moveTo(32, 76)
      ..lineTo(48, 60)
      ..lineTo(58, 64)
      ..lineTo(70, 48)
      ..lineTo(82, 56);
    canvas.drawPath(chartPath, linePaint);

    void drawNode(double cx, double cy, double r, Color fill) {
      canvas.drawCircle(Offset(cx, cy), r, Paint()..color = fill);
      canvas.drawCircle(
        Offset(cx, cy),
        r,
        Paint()
          ..color = ArthaColors.primary
          ..strokeWidth = 2.5
          ..style = PaintingStyle.stroke,
      );
    }

    drawNode(48, 60, 4.0, Colors.white);
    drawNode(58, 64, 3.5, Colors.white);
    drawNode(70, 48, 4.5, ArthaColors.accent);

    // 3 ascending vertical bars at bottom-right
    canvas.drawRRect(
      RRect.fromRectAndRadius(
          const Rect.fromLTWH(64, 82, 6, 14), const Radius.circular(1.5)),
      Paint()..color = Colors.white,
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(
          const Rect.fromLTWH(73, 76, 6, 20), const Radius.circular(1.5)),
      Paint()..color = Colors.white,
    );
    canvas.drawRRect(
      RRect.fromRectAndRadius(
          const Rect.fromLTWH(82, 69, 6, 27), const Radius.circular(1.5)),
      Paint()..color = ArthaColors.accent,
    );

    // Sweeping diagonal Ocean Breeze arc
    final arcGrad = const LinearGradient(
      begin: Alignment.bottomLeft,
      end: Alignment.topRight,
      colors: [ArthaColors.secondary, ArthaColors.accent],
    ).createShader(const Rect.fromLTWH(5, 26, 103, 76));

    final arcPath = Path()
      ..moveTo(6, 102)
      ..cubicTo(36, 74, 72, 52, 92, 26)
      ..cubicTo(84, 56, 46, 82, 6, 102)
      ..close();
    canvas.drawPath(arcPath, Paint()..shader = arcGrad);

    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _ArthaLogoPainter oldDelegate) =>
      oldDelegate.darkBackground != darkBackground;
}
