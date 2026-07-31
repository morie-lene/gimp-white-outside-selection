#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Paint the one-pixel outer ring of the current selection solid white."""

import sys

import gi

gi.require_version("Gimp", "3.0")
from gi.repository import Gimp, GLib


PROCEDURE_NAME = "plug-in-white-outside-selection"
MENU_LABEL = "選択範囲の外側1pxを白に"


class OuterRingError(RuntimeError):
    """Raised when the operation cannot be completed safely."""


def _require(success, message):
    if not success:
        raise OuterRingError(message)


def _paint_outer_ring(image, drawable):
    """Paint grow(binary selection, 1) - binary selection, then restore it."""

    selection = image.get_selection()
    if selection is None:
        raise OuterRingError("現在の選択マスクを取得できなかった。")

    original_selection = None
    binary_selection = None
    context_pushed = False
    undo_started = False
    operation_error = None
    cleanup_errors = []

    try:
        _require(Gimp.context_push(), "GIMPの描画文脈を保存できなかった。")
        context_pushed = True

        _require(
            Gimp.context_set_opacity(100.0),
            "描画不透明度を100%に設定できなかった。",
        )
        _require(
            Gimp.context_set_paint_mode(Gimp.LayerMode.NORMAL),
            "描画方式を標準に設定できなかった。",
        )

        _require(image.undo_group_start(), "取り消し群を開始できなかった。")
        undo_started = True

        original_selection = selection.copy()
        if original_selection is None:
            raise OuterRingError("元の選択範囲を一時複製できなかった。")

        # Binarize before growing. Sharpening grow(S) - S afterwards would
        # miss outer pixels along a soft boundary.
        _require(
            Gimp.Selection.sharpen(image),
            "作業用の選択範囲を二値化できなかった。",
        )
        binary_selection = selection.copy()
        if binary_selection is None:
            raise OuterRingError("二値化した選択範囲を一時複製できなかった。")

        _require(
            Gimp.Selection.grow(image, 1),
            "選択範囲を1ピクセル拡大できなかった。",
        )
        _require(
            selection.combine_masks(
                binary_selection,
                Gimp.ChannelOps.SUBTRACT,
                0,
                0,
            ),
            "拡大した選択範囲から二値化した元の範囲を除けなかった。",
        )

        # With an empty selection, edit_fill() fills the entire drawable.
        # Skip it when no outer pixel exists, notably for a full-image selection.
        if not Gimp.Selection.is_empty(image):
            _require(
                drawable.edit_fill(Gimp.FillType.WHITE),
                "外周を白で塗れなかった。",
            )
    except Exception as error:  # GI calls may raise GLib.Error directly.
        operation_error = error
    finally:
        if original_selection is not None:
            try:
                _require(
                    selection.combine_masks(
                        original_selection,
                        Gimp.ChannelOps.REPLACE,
                        0,
                        0,
                    ),
                    "元の選択範囲を復元できなかった。",
                )
            except Exception as error:
                cleanup_errors.append(str(error))

        if binary_selection is not None:
            try:
                _require(
                    binary_selection.delete(),
                    "二値選択の一時複製を削除できなかった。",
                )
            except Exception as error:
                cleanup_errors.append(str(error))

        if original_selection is not None:
            try:
                _require(
                    original_selection.delete(),
                    "元選択の一時複製を削除できなかった。",
                )
            except Exception as error:
                cleanup_errors.append(str(error))

        if undo_started:
            try:
                _require(image.undo_group_end(), "取り消し群を終了できなかった。")
            except Exception as error:
                cleanup_errors.append(str(error))

        if context_pushed:
            try:
                _require(Gimp.context_pop(), "GIMPの描画文脈を復元できなかった。")
            except Exception as error:
                cleanup_errors.append(str(error))

        # A failed display flush does not invalidate the pixel result.
        try:
            Gimp.displays_flush()
        except Exception:
            pass

    if operation_error is not None or cleanup_errors:
        details = []
        if operation_error is not None:
            details.append(str(operation_error) or operation_error.__class__.__name__)
        details.extend(cleanup_errors)
        raise OuterRingError(" / ".join(details))


def _error_result(procedure, status, message):
    return procedure.new_return_values(status, GLib.Error(message))


def white_outside_selection_run(
    procedure,
    _run_mode,
    image,
    drawables,
    _config,
    _data,
):
    if image is None:
        return _error_result(
            procedure,
            Gimp.PDBStatusType.CALLING_ERROR,
            "画像が指定されていない。",
        )

    if drawables is None or len(drawables) != 1:
        return _error_result(
            procedure,
            Gimp.PDBStatusType.CALLING_ERROR,
            "編集する描画対象を一つだけ選んでくれ。",
        )

    drawable = drawables[0]

    try:
        drawable_image = drawable.get_image()
        if (
            drawable_image is None
            or drawable_image.get_id() != image.get_id()
        ):
            raise OuterRingError(
                "描画対象は、選択範囲を取得する画像と同じ画像に属していない。"
            )

        if drawable.is_indexed():
            raise OuterRingError(
                "索引色の描画対象では純白を保証できない。RGBか灰色へ変換してくれ。"
            )

        if drawable.is_selection():
            raise OuterRingError(
                "選択マスク自身は描画対象にできない。通常の画素レイヤーを選んでくれ。"
            )

        nonpixel_layer = drawable.is_text_layer()
        for method_name in ("is_vector_layer", "is_link_layer"):
            layer_type_check = getattr(drawable, method_name, None)
            if layer_type_check is not None and layer_type_check():
                nonpixel_layer = True

        if nonpixel_layer:
            raise OuterRingError(
                "文字・ベクター・連結レイヤーは編集性を保つため対象外。"
                "通常の画素レイヤーへ変換してくれ。"
            )

        if drawable.is_group_layer():
            raise OuterRingError("レイヤー群ではなく、編集するレイヤーを一つ選んでくれ。")

        if drawable.get_lock_content():
            raise OuterRingError("描画対象の画素が固定されている。固定を解除してくれ。")

        if isinstance(drawable, Gimp.Layer) and drawable.get_lock_alpha():
            raise OuterRingError(
                "レイヤーのアルファが固定されている。固定を解除してくれ。"
            )

        # In GIMP, an empty selection means that edit operations affect the
        # whole drawable. Reject it before creating any temporary state.
        if Gimp.Selection.is_empty(image):
            raise OuterRingError("先に非空の選択範囲を作ってくれ。")

        _paint_outer_ring(image, drawable)
    except Exception as error:
        message = str(error) or error.__class__.__name__
        return _error_result(
            procedure,
            Gimp.PDBStatusType.EXECUTION_ERROR,
            message,
        )

    return procedure.new_return_values(Gimp.PDBStatusType.SUCCESS, None)


class WhiteOutsideSelection(Gimp.PlugIn):
    def do_query_procedures(self):
        return [PROCEDURE_NAME]

    def do_create_procedure(self, name):
        if name != PROCEDURE_NAME:
            return None

        procedure = Gimp.ImageProcedure.new(
            self,
            name,
            Gimp.PDBProcType.PLUGIN,
            white_outside_selection_run,
            None,
        )
        procedure.set_image_types("RGB*, GRAY*")
        procedure.set_sensitivity_mask(Gimp.ProcedureSensitivityMask.DRAWABLE)
        procedure.set_menu_label(MENU_LABEL)
        procedure.add_menu_path("<Image>/Select")
        procedure.set_documentation(
            "選択範囲の直外側一画素だけを不透明な白にする",
            "現在の選択を一画素拡大し、元の選択を差し引いた外周だけを"
            "現在の描画対象上で白く塗る。処理後は元の選択を復元する。",
            PROCEDURE_NAME,
        )

        return procedure


if __name__ == "__main__":
    Gimp.main(WhiteOutsideSelection.__gtype__, sys.argv)
