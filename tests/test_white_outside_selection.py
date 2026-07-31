import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
PLUGIN_PATH = (
    ROOT / "white-outside-selection" / "white-outside-selection.py"
)


class ImportOnlyPlugIn:
    pass


def load_plugin():
    gi = types.ModuleType("gi")
    repository = types.ModuleType("gi.repository")
    gi.require_version = lambda *_args: None
    gi.repository = repository
    repository.Gimp = types.SimpleNamespace(PlugIn=ImportOnlyPlugIn)
    repository.GLib = types.SimpleNamespace(Error=RuntimeError)

    with patch.dict(
        sys.modules,
        {
            "gi": gi,
            "gi.repository": repository,
        },
    ):
        spec = importlib.util.spec_from_file_location(
            "white_outside_selection_plugin",
            PLUGIN_PATH,
        )
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module


class FakeLayer:
    pass


class FakeDrawable(FakeLayer):
    def __init__(
        self,
        events,
        *,
        fill_success=True,
        content_locked=False,
        alpha_locked=False,
        group=False,
        indexed=False,
        selection=False,
        text_layer=False,
        vector_layer=False,
        link_layer=False,
    ):
        self.events = events
        self.fill_success = fill_success
        self.content_locked = content_locked
        self.alpha_locked = alpha_locked
        self.group = group
        self.indexed = indexed
        self.selection = selection
        self.text_layer = text_layer
        self.vector_layer = vector_layer
        self.link_layer = link_layer
        self.image = None

    def get_image(self):
        return self.image

    def is_group_layer(self):
        return self.group

    def is_indexed(self):
        return self.indexed

    def is_selection(self):
        return self.selection

    def is_text_layer(self):
        return self.text_layer

    def is_vector_layer(self):
        return self.vector_layer

    def is_link_layer(self):
        return self.link_layer

    def get_lock_content(self):
        return self.content_locked

    def get_lock_alpha(self):
        return self.alpha_locked

    def edit_fill(self, fill_type):
        self.events.append(("edit_fill", fill_type))
        return self.fill_success


class FakeChannelCopy:
    def __init__(self, events, label):
        self.events = events
        self.label = label

    def delete(self):
        self.events.append(("delete", self))
        return True


class FakeSelectionChannel:
    def __init__(self, events, combine_results=None):
        self.events = events
        self.combine_results = list(combine_results or [True, True])
        self.original_copy = FakeChannelCopy(events, "original")
        self.binary_copy = FakeChannelCopy(events, "binary")
        self.copy_results = [self.original_copy, self.binary_copy]

    def copy(self):
        channel_copy = self.copy_results.pop(0)
        self.events.append(("copy", channel_copy))
        return channel_copy

    def combine_masks(self, other, operation, offx, offy):
        self.events.append(("combine_masks", operation, offx, offy, other))
        return self.combine_results.pop(0)


class FakeImage:
    def __init__(self, events, selection):
        self.events = events
        self.selection = selection
        self.image_id = object()

    def get_id(self):
        return self.image_id

    def get_selection(self):
        self.events.append(("get_selection",))
        return self.selection

    def undo_group_start(self):
        self.events.append(("undo_group_start",))
        return True

    def undo_group_end(self):
        self.events.append(("undo_group_end",))
        return True


class FakeProcedure:
    def new_return_values(self, status, error):
        return status, error


class FakeSelectionAPI:
    def __init__(self, events, empty_results):
        self.events = events
        self.empty_results = list(empty_results)

    def is_empty(self, image):
        self.events.append(("is_empty", image))
        return self.empty_results.pop(0)

    def grow(self, image, amount):
        self.events.append(("grow", image, amount))
        return True

    def sharpen(self, image):
        self.events.append(("sharpen", image))
        return True


class FakeGimp:
    class PDBStatusType:
        SUCCESS = "success"
        CALLING_ERROR = "calling-error"
        EXECUTION_ERROR = "execution-error"

    class ChannelOps:
        SUBTRACT = "subtract"
        REPLACE = "replace"

    class FillType:
        WHITE = "white"

    class LayerMode:
        NORMAL = "normal"

    Layer = FakeLayer

    def __init__(self, events, empty_results):
        self.events = events
        self.Selection = FakeSelectionAPI(
            events,
            empty_results,
        )

    def context_push(self):
        self.events.append(("context_push",))
        return True

    def context_pop(self):
        self.events.append(("context_pop",))
        return True

    def context_set_opacity(self, opacity):
        self.events.append(("context_set_opacity", opacity))
        return True

    def context_set_paint_mode(self, mode):
        self.events.append(("context_set_paint_mode", mode))
        return True

    def displays_flush(self):
        self.events.append(("displays_flush",))
        return True


class WhiteOutsideSelectionTests(unittest.TestCase):
    def setUp(self):
        self.plugin = load_plugin()
        self.plugin.GLib = types.SimpleNamespace(Error=RuntimeError)

    def build_case(self, empty_results, **drawable_options):
        events = []
        selection = FakeSelectionChannel(events)
        saved = selection.original_copy
        image = FakeImage(events, selection)
        drawable = FakeDrawable(events, **drawable_options)
        drawable.image = image
        gimp = FakeGimp(events, empty_results)
        self.plugin.Gimp = gimp
        return events, saved, selection, image, drawable, gimp

    def test_paints_only_nonempty_outer_ring_and_restores_selection(self):
        events, saved, selection, image, drawable, gimp = self.build_case(
            [False, False]
        )
        binary_saved = selection.binary_copy

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.SUCCESS, status)
        self.assertIsNone(error)
        self.assertIn(("grow", image, 1), events)
        self.assertIn(
            ("combine_masks", gimp.ChannelOps.SUBTRACT, 0, 0, binary_saved),
            events,
        )
        self.assertIn(("sharpen", image), events)
        self.assertIn(("edit_fill", gimp.FillType.WHITE), events)
        self.assertIn(
            ("combine_masks", gimp.ChannelOps.REPLACE, 0, 0, saved),
            events,
        )
        self.assertLess(
            events.index(("edit_fill", gimp.FillType.WHITE)),
            events.index(
                ("combine_masks", gimp.ChannelOps.REPLACE, 0, 0, saved)
            ),
        )
        self.assertLess(
            events.index(("sharpen", image)),
            events.index(("grow", image, 1)),
        )
        self.assertIn(("delete", binary_saved), events)
        self.assertIn(("delete", saved), events)
        self.assertIn(("undo_group_end",), events)
        self.assertIn(("context_pop",), events)

    def test_full_image_selection_never_fills_entire_drawable(self):
        events, _saved, _selection, image, drawable, gimp = self.build_case(
            [False, True]
        )

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.SUCCESS, status)
        self.assertIsNone(error)
        self.assertFalse(any(event[0] == "edit_fill" for event in events))
        self.assertIn(("undo_group_end",), events)
        self.assertIn(("context_pop",), events)

    def test_soft_selection_that_sharpens_to_empty_never_fills_drawable(self):
        events, _saved, _selection, image, drawable, gimp = self.build_case(
            [False, True]
        )

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.SUCCESS, status)
        self.assertIsNone(error)
        self.assertIn(("sharpen", image), events)
        self.assertIn(("grow", image, 1), events)
        self.assertFalse(any(event[0] == "edit_fill" for event in events))
        self.assertIn(("undo_group_end",), events)
        self.assertIn(("context_pop",), events)

    def test_empty_initial_selection_is_rejected_before_mutation(self):
        events, _saved, _selection, image, drawable, gimp = self.build_case(
            [True]
        )

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("非空", str(error))
        self.assertFalse(any(event[0] == "context_push" for event in events))
        self.assertFalse(any(event[0] == "edit_fill" for event in events))

    def test_fill_failure_still_restores_selection_and_closes_state(self):
        events, saved, selection, image, drawable, gimp = self.build_case(
            [False, False],
            fill_success=False,
        )
        binary_saved = selection.binary_copy

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("白で塗れなかった", str(error))
        self.assertIn(
            ("combine_masks", gimp.ChannelOps.REPLACE, 0, 0, saved),
            events,
        )
        self.assertIn(("delete", binary_saved), events)
        self.assertIn(("delete", saved), events)
        self.assertIn(("undo_group_end",), events)
        self.assertIn(("context_pop",), events)

    def test_restore_failure_still_deletes_copies_and_closes_state(self):
        events, saved, selection, image, drawable, gimp = self.build_case(
            [False, False]
        )
        binary_saved = selection.binary_copy
        selection.combine_results = [True, False]

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("復元", str(error))
        self.assertIn(("delete", binary_saved), events)
        self.assertIn(("delete", saved), events)
        self.assertIn(("undo_group_end",), events)
        self.assertIn(("context_pop",), events)

    def test_locked_alpha_is_rejected_without_mutation(self):
        events, _saved, _selection, image, drawable, gimp = self.build_case(
            [],
            alpha_locked=True,
        )

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("アルファ", str(error))
        self.assertEqual([], events)

    def test_drawable_from_another_image_is_rejected_without_mutation(self):
        events, _saved, selection, image, drawable, gimp = self.build_case([])
        drawable.image = FakeImage(events, selection)

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("同じ画像", str(error))
        self.assertEqual([], events)

    def test_indexed_drawable_is_rejected_without_mutation(self):
        events, _saved, _selection, image, drawable, gimp = self.build_case(
            [],
            indexed=True,
        )

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("索引色", str(error))
        self.assertEqual([], events)

    def test_selection_mask_is_rejected_without_mutation(self):
        events, _saved, _selection, image, drawable, gimp = self.build_case(
            [],
            selection=True,
        )

        status, error = self.plugin.white_outside_selection_run(
            FakeProcedure(),
            None,
            image,
            [drawable],
            None,
            None,
        )

        self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
        self.assertIn("選択マスク", str(error))
        self.assertEqual([], events)

    def test_nonpixel_layers_are_rejected_without_mutation(self):
        for layer_kind in ("text_layer", "vector_layer", "link_layer"):
            with self.subTest(layer_kind=layer_kind):
                events, _saved, _selection, image, drawable, gimp = (
                    self.build_case([], **{layer_kind: True})
                )

                status, error = self.plugin.white_outside_selection_run(
                    FakeProcedure(),
                    None,
                    image,
                    [drawable],
                    None,
                    None,
                )

                self.assertEqual(gimp.PDBStatusType.EXECUTION_ERROR, status)
                self.assertIn("編集性", str(error))
                self.assertEqual([], events)


if __name__ == "__main__":
    unittest.main()
