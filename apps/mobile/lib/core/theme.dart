import 'package:material_ui/material_ui.dart';

class ArthaColors {
  // Official ARTHA Ocean Breeze Design System
  static const background = Color(0xFFE8F6FF);
  static const backgroundSupporting = Color(0xFFF4F9FF);
  static const surface = Color(0xFFFFFFFF);
  static const surfaceSlate = Color(0xFFD6ECFF);

  static const primary = Color(0xFF0B3D91);
  static const secondary = Color(0xFF3BA7F2);
  static const accent = Color(0xFF3BA7F2);
  static const mint = Color(0xFF7FE7D6);

  // Supporting semantic & neutral tokens
  static const navy = Color(0xFF0B3D91);
  static const slateBlue = Color(0xFF4773A8);
  static const textPrimary = Color(0xFF102344);
  static const textSecondary = Color(0xFF5A6B86);
  static const border = Color(0xFFD5E6F7);

  static const blue = secondary;
  static const canvas = background;
  static const info = Color(0xFF3BA7F2);
  static const danger = Color(0xFFDC4C55);
  static const warning = Color(0xFFE6A23C);
  static const success = Color(0xFF16A085);
}

class ArthaSpacing {
  static const double xs = 4;
  static const double sm = 8;
  static const double md = 12;
  static const double lg = 16;
  static const double xl = 20;
}

class ArthaRadii {
  static const double card = 14;
  static const double button = 12;
  static const double chip = 10;
  static const double pill = 20;
}

ThemeData buildArthaTheme() {
  return ThemeData(
    useMaterial3: true,
    brightness: Brightness.light,
    scaffoldBackgroundColor: ArthaColors.background,
    colorScheme: const ColorScheme.light(
      primary: ArthaColors.primary,
      secondary: ArthaColors.secondary,
      tertiary: ArthaColors.accent,
      surface: ArthaColors.surface,
      error: ArthaColors.danger,
      onPrimary: Colors.white,
      onSecondary: Colors.white,
      onSurface: ArthaColors.textPrimary,
    ),
    textTheme: const TextTheme(
      displaySmall: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w800,
        letterSpacing: -0.5,
      ),
      headlineSmall: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w700,
      ),
      titleMedium: TextStyle(
        color: ArthaColors.textPrimary,
        fontWeight: FontWeight.w600,
      ),
      bodyMedium: TextStyle(
        color: ArthaColors.textPrimary,
      ),
      bodySmall: TextStyle(
        color: ArthaColors.textSecondary,
      ),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: ArthaColors.surface,
      foregroundColor: ArthaColors.navy,
      elevation: 0,
      centerTitle: false,
      surfaceTintColor: Colors.transparent,
    ),
    cardTheme: CardThemeData(
      color: ArthaColors.surface,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(14),
        side: const BorderSide(color: ArthaColors.border),
      ),
    ),
    elevatedButtonTheme: ElevatedButtonThemeData(
      style: ElevatedButton.styleFrom(
        backgroundColor: ArthaColors.primary,
        foregroundColor: Colors.white,
        elevation: 0,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
        textStyle: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: ArthaColors.navy,
        backgroundColor: ArthaColors.surface,
        side: const BorderSide(color: ArthaColors.border),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: ArthaColors.backgroundSupporting,
      labelStyle: const TextStyle(color: ArthaColors.textSecondary),
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: ArthaColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: ArthaColors.primary, width: 1.8),
      ),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
    ),
  );
}
