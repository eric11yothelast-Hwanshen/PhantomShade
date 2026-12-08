package com.hwanshen.phantomshade.ui.components

import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.graphics.vector.path
import androidx.compose.ui.unit.dp

/**
 * Lightweight 24dp vector icons complementing `androidx.compose.material:material-icons-core`
 * without adding the 15 MB `material-icons-extended` dependency.
 */
object ShadeIcons {

    val Notes: ImageVector by lazy {
        icon("ShadeNotes") {
            moveTo(5f, 3f)
            lineTo(19f, 3f)
            curveTo(20.1f, 3f, 21f, 3.9f, 21f, 5f)
            lineTo(21f, 15f)
            lineTo(15f, 21f)
            lineTo(5f, 21f)
            curveTo(3.9f, 21f, 3f, 20.1f, 3f, 19f)
            lineTo(3f, 5f)
            curveTo(3f, 3.9f, 3.9f, 3f, 5f, 3f)
            close()
            moveTo(7f, 8f)
            horizontalLineTo(17f)
            verticalLineTo(10f)
            horizontalLineTo(7f)
            close()
            moveTo(7f, 12f)
            horizontalLineTo(13f)
            verticalLineTo(14f)
            horizontalLineTo(7f)
            close()
            moveTo(14f, 19.5f)
            lineTo(19.5f, 14f)
            horizontalLineTo(14f)
            close()
        }
    }

    val Checklist: ImageVector by lazy {
        icon("ShadeChecklist") {
            moveTo(3f, 7f)
            lineTo(5f, 9f)
            lineTo(9f, 5f)
            lineTo(7.6f, 3.6f)
            lineTo(5f, 6.2f)
            lineTo(4.4f, 5.6f)
            close()
            moveTo(11f, 5f)
            horizontalLineTo(21f)
            verticalLineTo(7f)
            horizontalLineTo(11f)
            close()
            moveTo(3f, 13f)
            lineTo(5f, 15f)
            lineTo(9f, 11f)
            lineTo(7.6f, 9.6f)
            lineTo(5f, 12.2f)
            lineTo(4.4f, 11.6f)
            close()
            moveTo(11f, 11f)
            horizontalLineTo(21f)
            verticalLineTo(13f)
            horizontalLineTo(11f)
            close()
            moveTo(11f, 17f)
            horizontalLineTo(21f)
            verticalLineTo(19f)
            horizontalLineTo(11f)
            close()
            moveTo(4f, 17f)
            horizontalLineTo(8f)
            verticalLineTo(19f)
            horizontalLineTo(4f)
            close()
        }
    }

    val Palette: ImageVector by lazy {
        icon("ShadePalette") {
            moveTo(12f, 3f)
            curveTo(7.03f, 3f, 3f, 7.03f, 3f, 12f)
            curveTo(3f, 16.97f, 7.03f, 21f, 12f, 21f)
            curveTo(12.83f, 21f, 13.5f, 20.33f, 13.5f, 19.5f)
            curveTo(13.5f, 19.11f, 13.35f, 18.76f, 13.11f, 18.49f)
            curveTo(12.88f, 18.23f, 12.73f, 17.88f, 12.73f, 17.5f)
            curveTo(12.73f, 16.67f, 13.4f, 16f, 14.23f, 16f)
            horizontalLineTo(16f)
            curveTo(18.76f, 16f, 21f, 13.76f, 21f, 11f)
            curveTo(21f, 6.58f, 16.97f, 3f, 12f, 3f)
            close()
            moveTo(6.5f, 12f)
            curveTo(5.67f, 12f, 5f, 11.33f, 5f, 10.5f)
            curveTo(5f, 9.67f, 5.67f, 9f, 6.5f, 9f)
            curveTo(7.33f, 9f, 8f, 9.67f, 8f, 10.5f)
            curveTo(8f, 11.33f, 7.33f, 12f, 6.5f, 12f)
            close()
            moveTo(9.5f, 8f)
            curveTo(8.67f, 8f, 8f, 7.33f, 8f, 6.5f)
            curveTo(8f, 5.67f, 8.67f, 5f, 9.5f, 5f)
            curveTo(10.33f, 5f, 11f, 5.67f, 11f, 6.5f)
            curveTo(11f, 7.33f, 10.33f, 8f, 9.5f, 8f)
            close()
            moveTo(14.5f, 8f)
            curveTo(13.67f, 8f, 13f, 7.33f, 13f, 6.5f)
            curveTo(13f, 5.67f, 13.67f, 5f, 14.5f, 5f)
            curveTo(15.33f, 5f, 16f, 5.67f, 16f, 6.5f)
            curveTo(16f, 7.33f, 15.33f, 8f, 14.5f, 8f)
            close()
            moveTo(17.5f, 12f)
            curveTo(16.67f, 12f, 16f, 11.33f, 16f, 10.5f)
            curveTo(16f, 9.67f, 16.67f, 9f, 17.5f, 9f)
            curveTo(18.33f, 9f, 19f, 9.67f, 19f, 10.5f)
            curveTo(19f, 11.33f, 18.33f, 12f, 17.5f, 12f)
            close()
        }
    }

    val Mic: ImageVector by lazy {
        icon("ShadeMic") {
            moveTo(12f, 14f)
            curveTo(13.66f, 14f, 15f, 12.66f, 15f, 11f)
            verticalLineTo(5f)
            curveTo(15f, 3.34f, 13.66f, 2f, 12f, 2f)
            curveTo(10.34f, 2f, 9f, 3.34f, 9f, 5f)
            verticalLineTo(11f)
            curveTo(9f, 12.66f, 10.34f, 14f, 12f, 14f)
            close()
            moveTo(17.3f, 11f)
            curveTo(17.3f, 14f, 14.76f, 16.1f, 12f, 16.1f)
            curveTo(9.24f, 16.1f, 6.7f, 14f, 6.7f, 11f)
            horizontalLineTo(5f)
            curveTo(5f, 14.41f, 7.72f, 17.23f, 11f, 17.72f)
            verticalLineTo(21f)
            horizontalLineTo(13f)
            verticalLineTo(17.72f)
            curveTo(16.28f, 17.23f, 19f, 14.41f, 19f, 11f)
            close()
        }
    }

    val Shield: ImageVector by lazy {
        icon("ShadeShield") {
            moveTo(12f, 2f)
            lineTo(4f, 5.5f)
            verticalLineTo(11.1f)
            curveTo(4f, 16.15f, 7.41f, 20.85f, 12f, 22f)
            curveTo(16.59f, 20.85f, 20f, 16.15f, 20f, 11.1f)
            verticalLineTo(5.5f)
            close()
        }
    }

    val Storage: ImageVector by lazy {
        icon("ShadeStorage") {
            moveTo(4f, 4f)
            horizontalLineTo(20f)
            verticalLineTo(8f)
            horizontalLineTo(4f)
            close()
            moveTo(6f, 5.5f)
            horizontalLineTo(8f)
            verticalLineTo(6.5f)
            horizontalLineTo(6f)
            close()
            moveTo(4f, 10f)
            horizontalLineTo(20f)
            verticalLineTo(14f)
            horizontalLineTo(4f)
            close()
            moveTo(6f, 11.5f)
            horizontalLineTo(8f)
            verticalLineTo(12.5f)
            horizontalLineTo(6f)
            close()
            moveTo(4f, 16f)
            horizontalLineTo(20f)
            verticalLineTo(20f)
            horizontalLineTo(4f)
            close()
            moveTo(6f, 17.5f)
            horizontalLineTo(8f)
            verticalLineTo(18.5f)
            horizontalLineTo(6f)
            close()
        }
    }

    val Sparkles: ImageVector by lazy {
        icon("ShadeSparkles") {
            moveTo(12f, 2f)
            lineTo(13.9f, 8.1f)
            lineTo(20f, 10f)
            lineTo(13.9f, 11.9f)
            lineTo(12f, 18f)
            lineTo(10.1f, 11.9f)
            lineTo(4f, 10f)
            lineTo(10.1f, 8.1f)
            close()
            moveTo(19f, 15f)
            lineTo(19.9f, 17.1f)
            lineTo(22f, 18f)
            lineTo(19.9f, 18.9f)
            lineTo(19f, 21f)
            lineTo(18.1f, 18.9f)
            lineTo(16f, 18f)
            lineTo(18.1f, 17.1f)
            close()
        }
    }

    val Bolt: ImageVector by lazy {
        icon("ShadeBolt") {
            moveTo(13f, 2f)
            lineTo(4f, 14f)
            horizontalLineTo(11f)
            lineTo(10f, 22f)
            lineTo(20f, 10f)
            horizontalLineTo(13f)
            close()
        }
    }

    val Link: ImageVector by lazy {
        icon("ShadeLink") {
            moveTo(3.9f, 12f)
            curveTo(3.9f, 10.29f, 5.29f, 8.9f, 7f, 8.9f)
            horizontalLineTo(11f)
            verticalLineTo(7f)
            horizontalLineTo(7f)
            curveTo(4.24f, 7f, 2f, 9.24f, 2f, 12f)
            curveTo(2f, 14.76f, 4.24f, 17f, 7f, 17f)
            horizontalLineTo(11f)
            verticalLineTo(15.1f)
            horizontalLineTo(7f)
            curveTo(5.29f, 15.1f, 3.9f, 13.71f, 3.9f, 12f)
            close()
            moveTo(8f, 13f)
            horizontalLineTo(16f)
            verticalLineTo(11f)
            horizontalLineTo(8f)
            close()
            moveTo(17f, 7f)
            horizontalLineTo(13f)
            verticalLineTo(8.9f)
            horizontalLineTo(17f)
            curveTo(18.71f, 8.9f, 20.1f, 10.29f, 20.1f, 12f)
            curveTo(20.1f, 13.71f, 18.71f, 15.1f, 17f, 15.1f)
            horizontalLineTo(13f)
            verticalLineTo(17f)
            horizontalLineTo(17f)
            curveTo(19.76f, 17f, 22f, 14.76f, 22f, 12f)
            curveTo(22f, 9.24f, 19.76f, 7f, 17f, 7f)
            close()
        }
    }

    val Chat: ImageVector by lazy {
        icon("ShadeChat") {
            moveTo(4f, 4f)
            horizontalLineTo(20f)
            curveTo(21.1f, 4f, 22f, 4.9f, 22f, 6f)
            verticalLineTo(16f)
            curveTo(22f, 17.1f, 21.1f, 18f, 20f, 18f)
            horizontalLineTo(7f)
            lineTo(3f, 21.5f)
            verticalLineTo(6f)
            curveTo(3f, 4.9f, 3.9f, 4f, 5f, 4f)
            close()
        }
    }

    val Pin: ImageVector by lazy {
        icon("ShadePin") {
            moveTo(16f, 12f)
            verticalLineTo(4f)
            horizontalLineTo(17f)
            verticalLineTo(2f)
            horizontalLineTo(7f)
            verticalLineTo(4f)
            horizontalLineTo(8f)
            verticalLineTo(12f)
            lineTo(6f, 14f)
            verticalLineTo(16f)
            horizontalLineTo(11.2f)
            verticalLineTo(22f)
            horizontalLineTo(12.8f)
            verticalLineTo(16f)
            horizontalLineTo(18f)
            verticalLineTo(14f)
            close()
        }
    }

    val QrCode: ImageVector by lazy {
        icon("ShadeQrCode") {
            moveTo(3f, 3f)
            horizontalLineTo(10f)
            verticalLineTo(10f)
            horizontalLineTo(3f)
            close()
            moveTo(5f, 5f)
            verticalLineTo(8f)
            horizontalLineTo(8f)
            verticalLineTo(5f)
            close()
            moveTo(14f, 3f)
            horizontalLineTo(21f)
            verticalLineTo(10f)
            horizontalLineTo(14f)
            close()
            moveTo(16f, 5f)
            verticalLineTo(8f)
            horizontalLineTo(19f)
            verticalLineTo(5f)
            close()
            moveTo(3f, 14f)
            horizontalLineTo(10f)
            verticalLineTo(21f)
            horizontalLineTo(3f)
            close()
            moveTo(5f, 16f)
            verticalLineTo(19f)
            horizontalLineTo(8f)
            verticalLineTo(16f)
            close()
            moveTo(14f, 14f)
            horizontalLineTo(17f)
            verticalLineTo(17f)
            horizontalLineTo(14f)
            close()
            moveTo(18f, 14f)
            horizontalLineTo(21f)
            verticalLineTo(21f)
            horizontalLineTo(14f)
            verticalLineTo(19f)
            horizontalLineTo(18f)
            close()
        }
    }

    val Download: ImageVector by lazy {
        icon("ShadeDownload") {
            moveTo(5f, 20f)
            horizontalLineTo(19f)
            verticalLineTo(18f)
            horizontalLineTo(5f)
            close()
            moveTo(19f, 9f)
            horizontalLineTo(15f)
            verticalLineTo(3f)
            horizontalLineTo(9f)
            verticalLineTo(9f)
            horizontalLineTo(5f)
            lineTo(12f, 16f)
            close()
        }
    }

    val Update: ImageVector by lazy {
        icon("ShadeUpdate") {
            moveTo(12f, 4f)
            curveTo(7.58f, 4f, 4f, 7.58f, 4f, 12f)
            horizontalLineTo(1.5f)
            lineTo(5f, 15.5f)
            lineTo(8.5f, 12f)
            horizontalLineTo(6f)
            curveTo(6f, 8.69f, 8.69f, 6f, 12f, 6f)
            curveTo(15.31f, 6f, 18f, 8.69f, 18f, 12f)
            curveTo(18f, 15.31f, 15.31f, 18f, 12f, 18f)
            curveTo(10.34f, 18f, 8.85f, 17.32f, 7.77f, 16.23f)
            lineTo(6.35f, 17.65f)
            curveTo(7.8f, 19.1f, 9.79f, 20f, 12f, 20f)
            curveTo(16.42f, 20f, 20f, 16.42f, 20f, 12f)
            curveTo(20f, 7.58f, 16.42f, 4f, 12f, 4f)
            close()
            moveTo(11f, 8f)
            verticalLineTo(13f)
            lineTo(15.2f, 15.5f)
            lineTo(16f, 14.2f)
            lineTo(12.5f, 12.1f)
            verticalLineTo(8f)
            close()
        }
    }

    val Eye: ImageVector by lazy {
        icon("ShadeEye") {
            moveTo(12f, 5f)
            curveTo(7f, 5f, 2.73f, 8.11f, 1f, 12.5f)
            curveTo(2.73f, 16.89f, 7f, 20f, 12f, 20f)
            curveTo(17f, 20f, 21.27f, 16.89f, 23f, 12.5f)
            curveTo(21.27f, 8.11f, 17f, 5f, 12f, 5f)
            close()
            moveTo(12f, 17f)
            curveTo(9.52f, 17f, 7.5f, 14.98f, 7.5f, 12.5f)
            curveTo(7.5f, 10.02f, 9.52f, 8f, 12f, 8f)
            curveTo(14.48f, 8f, 16.5f, 10.02f, 16.5f, 12.5f)
            curveTo(16.5f, 14.98f, 14.48f, 17f, 12f, 17f)
            close()
        }
    }

    private inline fun icon(
        name: String,
        block: androidx.compose.ui.graphics.vector.PathBuilder.() -> Unit,
    ): ImageVector {
        return ImageVector.Builder(
            name = name,
            defaultWidth = 24.dp,
            defaultHeight = 24.dp,
            viewportWidth = 24f,
            viewportHeight = 24f,
        ).apply {
            path(fill = SolidColor(Color.Black), pathBuilder = block)
        }.build()
    }
}
