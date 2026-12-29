import os
import tempfile
import unittest

from PyQt5 import QtGui

from streaming import config
from streaming.channels import icons
from streaming.channels.links import ChannelError
from streaming.channels.model import DEFAULT_CHANNELS
from streaming.channels.store import ChannelStore
from streaming.ui.form import ChannelForm


def png() -> bytes:
    with open(config.APP_ICON, "rb") as file:
        return icons.to_png(file.read())


class IconTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = folder.name
        self.store = ChannelStore(os.path.join(self.root, "c.db"))

    def copies(self) -> list[str]:
        path = os.path.join(self.root, config.ICON_FOLDER)
        return os.listdir(path) if os.path.isdir(path) else []

    def test_image_is_shrunk_and_others_are_refused(self) -> None:
        image = QtGui.QImage.fromData(png())
        self.assertLessEqual(max(image.width(), image.height()), icons.SIZE)
        for data in (b"<html></html>", b"\x89PNG broken"):
            with self.assertRaises(icons.IconError):
                icons.to_png(data)

    def test_replace_delete_and_reset_clean_up(self) -> None:
        self.store.add("Extra", "https://example.com/a", png())
        extra = self.store.load()[-1]
        self.assertTrue(os.path.isfile(extra.icon))
        self.store.update(1, "Geo News", DEFAULT_CHANNELS[0].url, png())
        self.store.update(1, "Geo News", DEFAULT_CHANNELS[0].url, b"")
        self.assertEqual(self.store.load()[0], DEFAULT_CHANNELS[0])
        self.assertEqual(len(self.copies()), 1)
        self.store.delete(extra.id)
        self.assertEqual(self.copies(), [])
        self.store.add("Extra", "https://example.com/a", png())
        self.store.reset()
        self.assertEqual(self.copies(), [])

    def test_built_in_logos_are_never_removed(self) -> None:
        name = os.path.basename(DEFAULT_CHANNELS[0].icon)
        logo = os.path.join(self.root, config.ICON_FOLDER, name)
        os.makedirs(os.path.dirname(logo))
        with open(logo, "wb") as file:
            file.write(png())
        icons.discard(self.root, logo)
        self.assertTrue(os.path.isfile(logo))

    def test_pasted_link_is_previewed(self) -> None:
        form = ChannelForm(self.store)
        form.txt_icon.setText("https://example.com/logo.png")
        self.assertTrue(form.preview_timer.isActive())
        form.preview_loader._deliver(form.preview_loader._request, "", png())
        self.assertFalse(form.lbl_icon.pixmap().isNull())
        form.reject()
        self.assertFalse(form.preview_timer.isActive())

    def test_refused_save_leaves_no_copy(self) -> None:
        with self.assertRaises(ChannelError):
            self.store.add("Geo News", "https://example.com/a", png())
        self.assertEqual(self.copies(), [])

    def test_form_saves_a_chosen_file_and_keeps_the_original(self) -> None:
        source = os.path.join(self.root, "logo.png")
        with open(source, "wb") as file:
            file.write(png())
        channel = self.store.load()[0]
        form = ChannelForm(self.store, channel)
        form.txt_icon.setText(f'"{source}"')
        form.save()
        form.icon_loader._work(form.icon_loader._request, source)
        saved = self.store.load()[0]
        self.assertNotEqual(saved.icon, channel.icon)
        self.assertEqual(len(self.copies()), 1)
        self.assertTrue(os.path.isfile(source))

    def test_bad_file_saves_nothing(self) -> None:
        form = ChannelForm(self.store, self.store.load()[0])
        form.txt_icon.setText(os.path.join(self.root, "missing.png"))
        with self.assertLogs(icons.log, "WARNING"):
            form.save()
            form.icon_loader._work(form.icon_loader._request, form._icon_source())
        self.assertIn("Couldn't get", form.lbl_status.text())
        self.assertTrue(form.btn_save.isEnabled())


if __name__ == "__main__":
    unittest.main()
