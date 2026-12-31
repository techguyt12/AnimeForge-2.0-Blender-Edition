# Raven v002 review

**Status: Review required.** Raven v002 starts from the delivered v001 Blender file and preserves its 17-bone skeleton, original Actions, character ID, crossed sheathed swords, scar, and sunglasses. The Beyond the Lens manga page guides appearance. A rendered comparison is for creative review rather than a record of approval.

| v001 finding | Severity | v002 change and review target |
| --- | --- | --- |
| Broad square suit with isolated shoulder pads | High | Tailored waist, layered coat hem, and raised collar. Check that the silhouette reads as Raven in front and profile. |
| Limited facial acting | High | Independent brows, jaw and mouth controls. Check whether the six expressions read at the same camera angle. |
| Frame of the glasses covers much of the face | Medium | Lower profile on the same black glasses; retain the scar and add the comic's ear stud and chin beard. Check identity in three-quarter. |
| Plain tactical costume | Medium | Charcoal coat panels, grey straps, muted red details, and gold sleeve trim. Check the wardrobe against the manga page. |
| Neutral pose lacks intent | High | A six-second silent test with a listen, weight shift, guard gesture, and release. Check hand, hip, and sword clearances in playback. |

The saved v001 renders used Eevee at 1280 × 720 and its action tests used Workbench. The v002 stills, orbit and acting test use Eevee at 1280 × 720, 24 fps. Review stills use 12 samples and the video tests use four. Tested in Blender 5.3.1 on the local Windows workstation. GPU memory was not measured.

## Reproduce

Run from this worktree. Choose a new output directory when rerunning.

```powershell
$blender = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
$page = '../AnimeForge-2.0-Blender-Edition/renders/motion-comic-30/source.png'
& $blender -b renders/raven-v001-final/raven.v001.blend --disable-autoexec --python-exit-code 2 --python character_factory/revive_raven.py -- $page renders/raven-v002
python character_factory/contact_sheet.py renders/raven-v002
```

The output includes a baseline face still, four final turnaround stills, six expression stills, a two-second neutral orbit, a six-second acting clip, the editable Blender file, and a JSON validation report. The contact sheets use Pillow. Use the saved Blender file to inspect the small head turns, mouth and brow keys, and existing walk Action. The sunglasses stay opaque in the review renders, so eyelid and gaze movement is keyed underneath but cannot be judged from those renders.

The mechanical test checks evaluated facial movement, armature and bone attachment, missing external image dependencies, and rendered resolution, frame rate and length. Sleeve, shoulder and hip transitions and sword clearance still need human playback review. The existing segmented FK rig has no continuous skin or production IK.
