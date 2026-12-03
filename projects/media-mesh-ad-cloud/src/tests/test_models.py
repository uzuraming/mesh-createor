import unittest
from datetime import datetime, timezone

from mmcloud.domain.models import (DesignDraft, DesignRequest, Display, Panel, Proposal,
                                   Rendition)


class RoundTripTest(unittest.TestCase):
    """保存先（Firestore）との受け渡しで中身が変わらないこと。"""

    def test_panel(self):
        p = Panel(id="p", name="1号", site_id="s", address="札幌", latitude=43.0, longitude=141.0,
                  width=135, height=70, orientation="北", lit_from="07:00", lit_until="22:00",
                  last_seen_at=datetime(2026, 12, 3, tzinfo=timezone.utc))
        self.assertEqual(Panel.from_dict(p.to_dict()), p)

    def test_draft_and_display(self):
        req = DesignRequest(kind="セール", message="m", shop_name="s", address_or_url="a")
        prop = Proposal(line1="a", line2="b", band="c", template="snow", fg="#ffffff", bg="#000000")
        d = DesignDraft(id="d", created_by="u", request=req, proposals=[prop])
        self.assertEqual(DesignDraft.from_dict(d.to_dict()), d)
        disp = Display(id="x", created_by="u", kind="セール", category="告知", title="t",
                       source="ai", request=req, proposal=prop,
                       renditions=[Rendition(width=135, height=70, video_path="v", image_path="i")])
        self.assertEqual(Display.from_dict(disp.to_dict()), disp)


if __name__ == "__main__":
    unittest.main()
