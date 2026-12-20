"""Minimal patient interface, painted directly at the display's pixel resolution."""
from functools import lru_cache
from pathlib import Path
import weakref
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from src import accessibility
from src import layout as L
from src.audio_feedback import spoken_french
from src.i18n import tr
from src.patient_controls import patient_buttons
from src.state_machine import ExercisePhase
from src.visualizer import draw_skeleton
from src.window_viewport import canvas_viewport
from src.willy import shared_guide
from src.silhouette import SilhouetteGuide, current_body, silhouette_frame
from src.willy_lines import cue_line_id, shared_script
from src.willy_overlay import bubble_layout, dim_outside, draw_bubble, ring, ring_zone

CANVAS_SIZE=L.CANVAS_SIZE  # Logical layout coordinates, not a fixed-resolution bitmap.
BG=(250,250,249)
TEXT=(20,32,38)
MUTED=(90,107,117)
FAINT=(164,174,180)
LINE=(214,224,228)
TEAL=(13,102,95)
TEAL_SOFT=(228,244,241)
SHADOW=(234,240,242)


def draw_brand_badge(p,x=32,y=24):
    """Minimal clinical cross mark beside the wordmark."""
    p.rect((x,y,x+36,y+36),fill=TEAL_SOFT,outline=(184,220,214),radius=10)
    p.rect((x+15,y+9,x+21,y+27),fill=TEAL,radius=2)
    p.rect((x+9,y+15,x+27,y+21),fill=TEAL,radius=2)


@lru_cache(maxsize=128)
def _font(size,bold=False):
    candidates=(["C:/Windows/Fonts/segoeuib.ttf","/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"] if bold else
                ["C:/Windows/Fonts/segoeui.ttf","/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path,max(1,size))
    return ImageFont.load_default(size=max(1,size))


class _Painter:
    """Scale coordinates and font sizes before rasterizing; never enlarge UI pixels.

    Text is written in French; with lang="en" every string is drawn in English (src.i18n).
    The accessibility settings (src.accessibility) make every font bigger and, in high contrast,
    every text at least 7:1 against what is behind it.
    """
    def __init__(self,image,viewport,lang="fr"):
        self.lang=lang
        self.image=image
        self.draw=ImageDraw.Draw(image)
        self.v=viewport
        self.sx=viewport.content_width/viewport.source_width
        self.sy=viewport.content_height/viewport.source_height
        self.scale=min(self.sx,self.sy)
        self.access=accessibility.current()
        self.text_scale=self.access.text_scale

    def point(self,x,y):
        return round(self.v.left+x*self.sx),round(self.v.top+y*self.sy)

    def box(self,bounds):
        return (*self.point(*bounds[:2]),*self.point(*bounds[2:]))

    def font(self,size,bold=False):
        return _font(round(size*self.scale*self.text_scale),bold)

    def behind(self,box):
        """The colour behind a pixel box, before anything is drawn over it."""
        width,height=self.image.size
        left,top=max(0,int(box[0])),max(0,int(box[1]))
        right,bottom=min(width,max(left+1,int(box[2]))),min(height,max(top+1,int(box[3])))
        region=np.asarray(self.image.crop((left,top,right,bottom))).reshape(-1,3)
        return tuple(int(v) for v in np.median(region,axis=0)) if len(region) else BG

    def ink(self,point,text,font,color):
        """The text colour actually used: unchanged, or made readable in high contrast."""
        if not self.access.high_contrast:
            return color
        return accessibility.readable(color,self.behind(self.draw.textbbox(point,text,font=font)))

    def put(self,point,text,font,color):
        self.draw.text(point,text,font=font,fill=self.ink(point,text,font,color))

    def text(self,xy,value,size=18,color=TEXT,bold=False):
        self.put(self.point(*xy),tr(str(value),self.lang),self.font(size,bold),color)

    def wrap(self,xy,value,width,size=18,color=TEXT,bold=False,max_lines=3):
        x,y=xy
        value=tr(str(value),self.lang)
        font=self.font(size,bold)
        lines=[]
        line=""
        for word in str(value).split():
            candidate=f"{line} {word}".strip()
            if self.draw.textlength(candidate,font=font)>width*self.sx and line:
                lines.append(line)
                line=word
            else:
                line=candidate
        if line:
            lines.append(line)
        if len(lines)>max_lines:
            lines=lines[:max_lines]
            while lines[-1] and self.draw.textlength(lines[-1]+"…",font=font)>width*self.sx:
                lines[-1]=lines[-1][:-1]
            lines[-1]+="…"
        for line in lines:
            self.text((x,y),line,size,color,bold)
            y+=size*1.4*self.text_scale
        return y

    def lines(self,value,width,size=18,bold=False):
        """How many lines `wrap` would use for this text, without drawing it."""
        font=self.font(size,bold)
        count,line=0,""
        for word in tr(str(value),self.lang).split():
            candidate=f"{line} {word}".strip()
            if self.draw.textlength(candidate,font=font)>width*self.sx and line:
                count,line=count+1,word
            else:
                line=candidate
        return count+(1 if line else 0)

    def right(self,xy,value,size=18,color=TEXT,bold=False):
        """Text that ends at x (it grows to the left)."""
        x,y=xy
        width=self.draw.textlength(tr(str(value),self.lang),font=self.font(size,bold))/self.sx
        self.text((x-width,y),value,size,color,bold)

    def fit(self,xy,value,width,size=18,color=TEXT,bold=False,min_size=18):
        """One line shrunk (down to min_size) to fit `width`; else two smaller lines. Returns the size used."""
        text=tr(str(value),self.lang)
        x,y=xy
        lowest=max(8,round(min_size/self.text_scale))  # large text may shrink back to the normal minimum
        for used in range(size,lowest-1,-1):
            if self.draw.textlength(text,font=self.font(used,bold))<=width*self.sx:
                self.put(self.point(x,y+(size-used)*.5),text,self.font(used,bold),color)
                return used
        # Two lines, never larger than the smallest single line tried, and every word narrow
        # enough for `width`: a lone long word ("Normalement" in large text) shrinks instead of
        # running into the buttons beside it.
        small=min(max(12,min_size-2),lowest)
        words=text.split() or [text]
        while small>8 and max(self.draw.textlength(w,font=self.font(small,bold)) for w in words)>width*self.sx:
            small-=1
        self.wrap((x,y-small*.35),text,width,small,color,bold,max_lines=2)
        return small

    def rect(self,bounds,fill=None,outline=None,radius=0):
        if outline is not None and self.access.high_contrast:
            outline=accessibility.readable(outline,fill or self.behind(self.box(bounds)),accessibility.OUTLINE_CONTRAST)
        if radius:
            self.draw.rounded_rectangle(self.box(bounds),radius=max(1,round(radius*self.scale)),
                fill=fill,outline=outline,width=max(1,round(self.scale)))
        else:
            self.draw.rectangle(self.box(bounds),fill=fill,outline=outline,width=max(1,round(self.scale)))

    def rule(self,x1,y1,x2,y2,color=LINE,width=1):
        if self.access.high_contrast:
            color=accessibility.readable(color,BG,accessibility.OUTLINE_CONTRAST)
        self.draw.line((*self.point(x1,y1),*self.point(x2,y2)),fill=color,width=max(1,round(width*self.scale)))


# Both-arm exercise (Phase 10.1): the same guidance, speaking of both arms.
BOTH_ARMS_TEXT={
    "Gardez les deux épaules et le coude visibles. Choisissez votre bras, puis commencez.":
        "Gardez les deux épaules et les deux coudes visibles, puis commencez.",
    "Gardez le bras baissé":"Gardez les bras baissés",
    "Replacez les deux épaules et le coude du bras suivi dans l’image.":"Replacez les deux épaules et les deux coudes dans l’image.",
    "Montrez le coude":"Montrez les coudes",
    "Vos épaules sont repérées. Le coude du bras suivi doit aussi rester visible.":
        "Vos épaules sont repérées. Vos deux coudes doivent aussi rester visibles.",
    "Baissez le bras":"Baissez les bras",
    "Levez le bras":"Levez les deux bras",
    "Montez doucement sur le côté, vers votre zone de mouvement.":
        "Montez doucement sur les côtés, en même temps, vers votre zone de mouvement.",
    "Ramenez doucement le bras au repos.":"Ramenez doucement les bras au repos.",
    "Levez doucement le bras sur le côté pour commencer le mouvement.":
        "Levez doucement les deux bras sur les côtés pour commencer le mouvement.",
    "Levez, maintenez, puis ramenez le bras au repos.":"Levez, maintenez, puis ramenez les bras au repos.",
}
# Arm raised forward, camera beside the patient (Phase 10.1): the same guidance, side-on.
FORWARD_TEXT={
    "Gardez les deux épaules et le coude visibles. Choisissez votre bras, puis commencez.":
        "Mettez-vous de profil, le bras travaillé vers la caméra. Un léger biais vers l'écran fonctionne.",
    "Replacez les deux épaules et le coude du bras suivi dans l’image.":
        "Replacez votre épaule, votre coude et votre tête côté caméra dans l’image.",
    "Vos épaules sont repérées. Le coude du bras suivi doit aussi rester visible.":
        "Votre épaule est repérée. Le coude doit aussi rester visible.",
    "Montez doucement sur le côté, vers votre zone de mouvement.":
        "Montez doucement devant vous, vers votre zone de mouvement.",
    "Levez doucement le bras sur le côté pour commencer le mouvement.":
        "Levez doucement le bras devant vous pour commencer le mouvement.",
}


def exercise_text(processor):
    """The guidance wording for the processor's exercise: {French: French} (empty for one arm sideways)."""
    if getattr(processor,"arm",None) == "both":
        return BOTH_ARMS_TEXT
    return FORWARD_TEXT if getattr(processor,"side_view",False) else {}


def side_turn(analysis,processor,lang="fr"):
    """Side-on (arm forward), facing the camera or showing it the other arm: the screen gives Willy's
    advice (E3.11, E3.12) as a title and a sentence, before any other guidance; else None."""
    cue=getattr(analysis,"cue",None)
    if not getattr(processor,"side_view",False) or getattr(cue,"code",None) not in ("side_on","wrong_side"):
        return None
    head,_,rest=shared_script().text(cue_line_id(cue),lang).partition(":")
    rest=rest.strip()
    return head.strip(), rest[:1].upper()+rest[1:], "CADRAGE"


def patient_guidance(analysis,mode,processor,lang="fr",sets=None,now=0.,override=None):
    """(title, body, status) for the guidance column; French, translated when drawn in English."""
    if override is not None:
        return override
    guidance=_guidance(analysis,mode,processor,lang,sets,now)
    wording=exercise_text(processor)
    return tuple(wording.get(text,text) for text in guidance)


def _guidance(analysis,mode,processor,lang,sets,now):
    if mode == "paused" and sets is not None and sets.waiting:
        if sets.resting:
            return ("Pause entre les séries",
                    f"Reprise possible dans {max(1,round(sets.rest_left(now)))} s. Relâchez l'épaule et respirez.","REPOS")
        return f"Série {sets.current_set+1}/{sets.sets}","Appuyez sur Reprendre quand vous le souhaitez.","PRÊT À REPRENDRE"
    if mode == "ready":
        return "Installez-vous", "Gardez les deux épaules et le coude visibles. Choisissez votre bras, puis commencez.", "AVANT DE COMMENCER"
    if mode == "paused":
        return "En pause", "Le comptage est arrêté. Reprenez quand vous voulez.", "SÉANCE EN PAUSE"
    if mode == "finished":
        return "Séance terminée", "Consultez les mesures ou commencez une nouvelle séance.", "BILAN"
    turn=side_turn(analysis,processor,lang)
    if turn is not None:
        return turn
    if analysis.status == "CALIBRATION":
        return "Gardez le bras baissé", "Calibrage en cours, restez immobile : l'exercice démarre tout seul.", "CALIBRAGE"
    if analysis.status in ("SUIVI PERDU","POSITION A AJUSTER"):
        return "Ajustez le cadrage", "Replacez les deux épaules et le coude du bras suivi dans l’image.", "SUIVI INTERROMPU"
    if analysis.status == "EPAULES PRETES":
        return "Montrez le coude", "Vos épaules sont repérées. Le coude du bras suivi doit aussi rester visible.", "CADRAGE"
    if analysis.status == "REPOS REQUIS":
        return "Baissez le bras", "Repartez de la position de repos.", "POSITION DE DÉPART"
    if analysis.cue.level.value == "WARNING":
        line_id=cue_line_id(analysis.cue)
        # the line's own wording for both arms or for the arm forward
        other=getattr(processor,"arm",None) == "both" or getattr(processor,"side_view",False)
        title=(shared_script().text(line_id,lang) if line_id and (lang == "en" or other) else spoken_french(analysis.cue))
        return title.split(".")[0], "Ajustez doucement la position, sans forcer.", "AJUSTEMENT"
    if getattr(processor,"progressive_rom",False):
        if analysis.phase == ExercisePhase.RISING:
            return "Levez à votre rythme", "Montez sans douleur puis maintenez un instant à votre maximum.", "EN COURS"
        if analysis.phase == ExercisePhase.HOLD:
            if analysis.hold_seconds >= processor.config.timing.min_hold_time_sec:
                return "Enregistré ! Redescendez", "Maximum enregistré : redescendez doucement jusqu’au repos.", "EN COURS"
            return "Maintenez un instant", "Gardez le bras immobile pour enregistrer votre maximum.", "EN COURS"
        if analysis.phase == ExercisePhase.LOWERING:
            return "Redescendez tout en bas", "Revenez doucement au repos pour valider la répétition.", "EN COURS"
        if analysis.status == "CADRAGE SERRE":
            return "Montrez le haut du corps", "Gardez la tête, les épaules et le coude visibles à l'écran.", "CADRAGE SERRÉ"
        return "Votre maximum du jour", "Levez sans douleur jusqu'à votre maximum, tenez 1 s, puis redescendez.", "EN COURS"
    if analysis.phase == ExercisePhase.RISING:
        return "Levez le bras", "Montez doucement jusqu'à la zone verte sur la silhouette.", "EN COURS"
    if analysis.phase == ExercisePhase.HOLD:
        if analysis.hold_seconds >= processor.config.timing.min_hold_time_sec:
            return "Tenu ! Redescendez", "Ramenez le bras tout en bas pour compter le mouvement.", "EN COURS"
        return "Zone atteinte ! Tenez", "Gardez le bras dans la zone colorée un court instant.", "EN COURS"
    if analysis.phase == ExercisePhase.LOWERING:
        return "Redescendez tout en bas", "Revenez doucement au repos pour valider la répétition.", "EN COURS"
    if analysis.status == "CADRAGE SERRE":
        return "Montrez le haut du corps", "Gardez la tête, les épaules et le coude visibles à l'écran.", "CADRAGE SERRÉ"
    return "Visez la zone colorée", "Levez le bras jusque dans la zone cible, tenez, puis redescendez.", "EN COURS"


def _button(p,button):
    left,top,right,bottom=button.bounds
    label=tr(button.label,p.lang)
    size=17 if button.primary else 16
    color=TEXT if button.enabled or button.selected else FAINT
    if button.primary:
        p.rect(button.bounds,fill=TEAL,radius=12)
        color=(255,255,255)
    elif getattr(button,"tone","") == "pain":  # calm warm coral, not an alarm
        p.rect(button.bounds,fill=(254,241,239),outline=(220,128,118),radius=11)
        color,size=(158,42,34),17
    else:
        fill=TEAL_SOFT if button.selected else (255,255,255)
        outline=TEAL if button.selected else (190,204,210) if button.enabled else LINE
        if button.selected:
            color=TEAL
        if not button.enabled:
            fill=BG
        p.rect(button.bounds,fill=fill,outline=outline,radius=11)
    bold=button.primary or button.selected or getattr(button,"tone","") == "pain"
    font=p.font(size,bold)
    text_width=p.draw.textlength(label,font=font)/p.sx
    if button.action == "silhouette_sex":
        dot_color=(228,98,176) if "Femme" in button.label else (24,122,214)
        cx,cy=p.point(left+16,(top+bottom)/2)
        r=max(3,round(5*p.scale))
        p.draw.ellipse((cx-r,cy-r,cx+r,cy+r),fill=dot_color)
    p.text((left+(right-left-text_width)/2,top+(bottom-top-size)/2-3),label,size,color,bold)


WILLY_BOX=L.WILLY_BOX  # Right column, beside the repetition count: visible in every view.
WILLY_STAGE_BOX=L.WILLY_STAGE_BOX  # The exercise demo: Willy steps into the large panel.


def _draw_willy(canvas,p,willy,analysis,mode,processor,mirror,speaking,box=WILLY_BOX,spotlight=None,toward="L"):
    """Willy, the guide, is always on screen; he only reflects state already computed.

    With a zone in the tour's spotlight, he points at it and looks at it (Phase 9.2). `toward`:
    the side of the screen where the patient's image is (on his right in the full-screen view).
    """
    guide=willy if willy is not None else shared_guide()
    if guide is None:
        return None
    guide.point_side="R" if box == WILLY_STAGE_BOX else toward  # point toward the bubble / the screen
    guide.glance_side=toward  # when nothing happens, he glances at the patient's image
    guide.point_at(None if spotlight is None else ((spotlight[0]+spotlight[2])/2,(spotlight[1]+spotlight[3])/2),box)
    guide.update(analysis,mode,processor,mirror=mirror,speaking=speaking)
    x1,y1,x2,y2=p.box(box)
    sprite=guide.render(x2-x1,y2-y1)
    _paste_willy(canvas,sprite,(x1,y1))
    return guide


def _paste_willy(canvas,sprite,xy):
    canvas.paste(Image.fromarray(sprite,"RGBA"),xy,Image.fromarray(sprite[...,3]))


def willy_point(guide,name,box=WILLY_BOX):
    """A body point of Willy drawn in `box`, in logical screen coordinates."""
    if guide is None:
        return (box[0]+box[2])/2,box[1]+40
    x,y=guide.anchor(name,box[2]-box[0],box[3]-box[1])
    return box[0]+x,box[1]+y


GUIDANCE_COLUMN=L.GUIDANCE_COLUMN


def _draw_overlay(canvas,p,overlay,guide,box,guidance_bottom=280):
    """The tour's spotlight, then Willy's bubble stably docked above Willy."""
    if overlay.compact:
        # Always dock Willy's compact speech bubble right above Willy inside the right sidebar
        # (never jumping into the middle of the camera video).
        candidates=[(1254,434,"bottom-right")]
        width,size=358,17
        for trial in (17,16,15,14):
            rect,_,_=bubble_layout(p,overlay,candidates,width,trial)
            size=trial
            if rect[1] >= guidance_bottom + 6:
                break
    elif overlay.willy_big:
        candidates,width,size=[(1250,432,"bottom-right"),(1250,140,"top-right")],372,20
    else:
        candidates=[(1250,432,"bottom-right"),(1010,600,"bottom-right"),(1010,144,"top-right"),(40,600,"bottom-left")]
        width,size=372,20
    if overlay.bubble and not overlay.compact:
        rect,_,_=bubble_layout(p,overlay,candidates,width,size)
        if rect[0] >= 860:
            p.rect(GUIDANCE_COLUMN,fill=BG)  # Willy talks here: the guidance text steps aside
    if overlay.spotlight is not None and not overlay.dim:
        ring_zone(p,overlay.spotlight)  # during exercise: point at the button without darkening the screen
    elif overlay.spotlight is not None:
        dim_outside(canvas,p,overlay.spotlight)
        if guide is not None:  # Willy stays bright: he is the one talking
            x1,y1,x2,y2=p.box(box)
            _paste_willy(canvas,guide.render(x2-x1,y2-y1),(x1,y1))
    if overlay.highlight and guide is not None:
        ring(p,willy_point(guide,overlay.highlight,box),radius=30 if overlay.highlight == "trunk" else 26)
    draw_bubble(canvas,p,overlay,candidates,willy_point(guide,"mouth",box),width=width,size=size)


_SILHOUETTE=SilhouetteGuide()


def _pill(p,xy,text,size=16,dot=None,center=False):
    text=tr(text,p.lang)
    font=p.font(size,True)
    width=p.draw.textlength(text,font=font)/p.sx+(30 if dot else 0)+28
    h=size*p.text_scale+18
    x,y=xy
    if center:
        x-=width/2
    p.rect((x,y,x+width,y+h),fill=(255,255,255),outline=(210,216,220),radius=14)
    if dot:
        cx,cy=p.point(x+20,y+h/2)
        r=max(2,round(6*p.scale))
        p.draw.ellipse((cx-r,cy-r,cx+r,cy+r),fill=dot)
    p.text((x+14+(26 if dot else 0),y+7),text,size,TEXT,True)


def _silhouette_labels(p,guide_text,placement_at=(46,144),instruction_at=(46,192)):
    instruction,placement,alignment=guide_text
    dot=(70,160,214) if alignment is None else (60,170,80) if alignment[0] else (245,140,40)
    _pill(p,placement_at,placement,15,dot)
    _pill(p,instruction_at,instruction,15,center=instruction_at[0] > 200)


_ANGLE_SMOOTH=weakref.WeakKeyDictionary()


def _draw_angle_gauge(p,analysis,processor,mode,guidance_bottom):
    """Sleek live elevation & target-zone bar inside the guidance card when room permits."""
    if mode != "running" or guidance_bottom > 274 or getattr(analysis,"status","") == "CALIBRATION":
        return
    abd=processor.config.abduction
    progressive=getattr(processor,"progressive_rom",False)
    prev_best=getattr(processor,"previous_best_deg",None)
    sess_best=getattr(processor,"session_best_deg",0.)
    t_min,t_max=abd.target_min_deg,abd.target_max_deg
    raw=(analysis.metrics or {}).get("abduction")
    try:
        prev=_ANGLE_SMOOTH.get(processor)
    except TypeError:
        prev=None
    if raw is None:
        angle=0. if prev is None else prev*.8
    else:
        angle=float(raw) if prev is None else prev+(float(raw)-prev)*.5
    if progressive:
        if prev_best is not None and raw is not None and float(raw) > prev_best:
            label=f"Préc. {prev_best:.0f}° · {float(raw):.0f}° (+{float(raw)-prev_best:.0f}°)"
        elif prev_best is not None:
            label=f"Préc. {prev_best:.0f}°" + (f" · {float(raw):.0f}°" if raw is not None else "")
        elif raw is not None:
            label=f"Max {max(sess_best,float(raw)):.0f}° · {float(raw):.0f}°"
        else:
            label=f"Max séance {sess_best:.0f}°"
    else:
        label=f"Cible {t_min:.0f}°–{t_max:.0f}°" if raw is None else f"Cible {t_min:.0f}°–{t_max:.0f}° · {float(raw):.0f}°"
    try:
        _ANGLE_SMOOTH[processor]=angle
    except TypeError:
        pass
    y=max(270,guidance_bottom+10)
    p.text((914,y),label,12,MUTED,True)
    bar_top=y+18*p.text_scale
    left,right,bar_h=914,1236,9
    p.rect((left,bar_top,right,bar_top+bar_h),fill=(232,238,240),radius=5)
    max_deg=150. if progressive else 120.
    if progressive:
        if prev_best is not None:
            mx=left+(right-left)*min(1.,float(prev_best)/max_deg)
            p.rect((mx-1,bar_top-2,mx+2,bar_top+bar_h+2),fill=(214,148,40),radius=1)
    else:
        tx0=left+(right-left)*min(1.,t_min/max_deg)
        tx1=left+(right-left)*min(1.,t_max/max_deg)
        p.rect((tx0,bar_top,tx1,bar_top+bar_h),fill=(196,232,222),radius=3)
    frac=min(1.,max(0.,angle/max_deg))
    if frac > .01:
        fill_x=left+(right-left)*frac
        if progressive:
            beat=prev_best is not None and angle >= prev_best
            holding=getattr(analysis,"phase",None) == ExercisePhase.HOLD
            bar_color=(46,164,104) if (beat or holding) else TEAL
        else:
            in_zone=t_min <= angle <= t_max
            over=angle > abd.overshoot_warn_deg
            bar_color=(220,132,42) if over else (46,164,104) if in_zone else TEAL
        p.rect((left,bar_top,max(left+8,fill_x),bar_top+bar_h),fill=bar_color,radius=5)


IN_STAGE_BUTTONS=("silhouette","silhouette_sex","replay_tour")


@lru_cache(maxsize=16)
def _chrome(width,height,lang,mode,arm,audio_enabled,details,help_visible,silhouette,results,show_controls,
            full_camera=False,access=None):
    """The parts of the patient screen that only change with its state, not with each frame.

    `access` (the accessibility settings' key) is only there so that a change redraws them.
    """
    viewport=canvas_viewport(CANVAS_SIZE,width,height)
    canvas=Image.new("RGB",(width,height),BG)
    p=_Painter(canvas,viewport,lang)
    p.rect((0,0,1280,96),fill=(255,255,255))
    p.rect((0,732,1280,840),fill=(255,255,255))
    draw_brand_badge(p,32,24)
    p.text((74,17),"mouvement",30/p.text_scale)  # clean clinical wordmark clearing top-bar controls
    p.text((78,56),"Épaule / séance guidée",13,TEAL,True)
    p.rule(0,96,1280,96)
    p.rule(0,732,1280,732)
    if show_controls:
        for button in patient_buttons(mode=mode,arm=arm,audio_enabled=audio_enabled,details=details,
                                      help_visible=help_visible,silhouette=silhouette,language=lang,results=results,
                                      full_camera=full_camera):
            if button.action not in IN_STAGE_BUTTONS:
                _button(p,button)
    else:
        p.text((32,766),"Utilisez les commandes de la page pour mettre en pause ou terminer.",16,MUTED)
        label={"right":"Bras droit","left":"Bras gauche"}.get(arm,"Deux bras")
        p.text((920,37),f"{label} · Son {'activé' if audio_enabled else 'coupé'}",15,MUTED)
    p.text((32,819),"Prototype éducatif · Mesures estimées. Arrêtez en cas de douleur.",11,MUTED)
    return canvas


def _calibration_hint(analysis):
    code=getattr(getattr(analysis,"cue",None),"code",None)
    if code in ("cal_lower_arm","cal_moved"):
        return "Baissez le bras et restez immobile un instant."
    if code in ("cal_show_shoulders","cal_show_shoulders_rest","cal_shoulders_apart","cal_shoulders_low_visibility"):
        return "Montrez vos deux épaules face à la caméra."
    if code in ("cal_show_side_rest","side_on","wrong_side","show_side"):
        return "Restez de profil, bras baissé le long du corps."
    return "Bras baissé et détendu : l'exercice démarre tout seul."


def _draw_calibration_loader(canvas,p,anchor_rect,analysis,lang):
    """Translucent loading card with progress bar shown over the camera during CALIBRATION."""
    progress,_=analysis.calibration_progress or (0.,0.)
    progress=min(1.,max(0.,float(progress)))
    ts=p.text_scale
    card_w=min(620,max(320,anchor_rect.width-56))
    card_h=round(69*ts+47)
    cx0=anchor_rect.x0+(anchor_rect.width-card_w)/2
    cy1=anchor_rect.y1-14
    cy0=cy1-card_h
    card=(cx0,cy0,cx0+card_w,cy1)
    _shade(canvas,p,card,alpha=.84,radius=16)
    p.rect(card,outline=(48,195,162),radius=16)
    y=cy0+13
    p.text((cx0+20,y),"CALIBRAGE · RESTEZ IMMOBILE",11,(128,232,206),True)
    pct=f"{round(progress*100)}%"
    pct_font=p.font(15,True)
    pct_w=p.draw.textlength(pct,font=pct_font)/p.sx
    p.text((cx0+card_w-20-pct_w,y-2),pct,15,ON_PANEL,True)
    y2=y+20*ts
    p.text((cx0+20,y2),"Calibrage de votre posture…",18,ON_PANEL,True)
    y3=y2+25*ts
    p.wrap((cx0+20,y3),_calibration_hint(analysis),card_w-40,13,ON_PANEL_MUTED,max_lines=1)
    bar_y=y3+24*ts
    track=(cx0+20,bar_y,cx0+card_w-20,bar_y+10)
    p.rect(track,fill=(62,74,80),radius=5)
    fill_w=max(12.,(card_w-40)*progress)
    p.rect((cx0+20,bar_y,cx0+20+fill_w,bar_y+10),fill=(48,205,165),radius=5)


def render_dashboard(camera_frame,analysis,processor,fps=0,mirror=True,audio_enabled=True,audio_status="",
                     *,mode="running",details=False,help_visible=False,show_controls=True,output_size=None,
                     willy=None,speaking=False,silhouette=False,lang="fr",overlay=None,sets=None,now=0.,results=False,
                     guidance=None,cache=True,full_camera=False,full_view=False):
    """The patient screen. `overlay` (src.willy_overlay.Overlay) adds Willy's bubble and the tour's spotlight.

    What doesn't change from frame to frame (background, title, top and bottom bars, footer) is
    drawn once per state into a cached layer (`cache=False` draws it fresh, for tests).
    `full_camera`: the patient chose the full-screen camera; `full_view`: draw that view now
    (src.desktop_app decides when: not during the tour, the help or the results).
    """
    width,height=output_size or CANVAS_SIZE
    if width <= 0 or height <= 0:
        width,height=CANVAS_SIZE
    if full_view:
        return _render_full_camera(camera_frame,analysis,processor,(width,height),mirror=mirror,mode=mode,
                                   details=details,willy=willy,speaking=speaking,silhouette=silhouette,lang=lang,
                                   overlay=overlay,sets=sets,now=now,guidance=guidance)
    viewport=canvas_viewport(CANVAS_SIZE,width,height)
    chrome_key=(width,height,lang,mode,processor.arm,audio_enabled,details,help_visible,
                silhouette,results,show_controls,full_camera,accessibility.current().key())
    canvas=(_chrome(*chrome_key) if cache else _chrome.__wrapped__(*chrome_key)).copy()
    p=_Painter(canvas,viewport,lang)
    p.text((32,108),"CAMÉRA",11,MUTED)

    video=camera_frame.copy()
    if details and analysis.landmarks:
        draw_skeleton(video,analysis.landmarks,processor.arm,None)
    if mirror:
        video=cv2.flip(video,1)
    guide_text=None
    if silhouette and not help_visible:
        guide_text=silhouette_frame(video,analysis,mode,processor,mirror,_SILHOUETTE,lang=lang)
    # Resample only the camera, directly into its final physical-pixel viewport.
    x1,y1,x2,y2=p.box(L.STAGE)
    p.rect((L.STAGE.x0-2,L.STAGE.y0-2,L.STAGE.x1+2,L.STAGE.y1+2),fill=(33,36,39),outline=(210,216,220),radius=10)
    vh,vw=video.shape[:2]
    scale=min((x2-x1)/vw,(y2-y1)/vh)
    video_width,video_height=max(1,round(vw*scale)),max(1,round(vh*scale))
    resized=cv2.resize(video,(video_width,video_height),interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    canvas.paste(Image.fromarray(cv2.cvtColor(resized,cv2.COLOR_BGR2RGB)),
                 (x1+(x2-x1-video_width)//2,y1+(y2-y1-video_height)//2))
    if guide_text is not None:
        _silhouette_labels(p,guide_text)
    if mode == "running" and getattr(analysis,"status","") == "CALIBRATION" and not help_visible:
        _draw_calibration_loader(canvas,p,L.STAGE,analysis,lang)

    p.rect((898,115,1256,319),fill=SHADOW,radius=16)
    p.rect((896,112,1254,316),fill=(255,255,255),outline=LINE,radius=16)
    title,body,status=patient_guidance(analysis,mode,processor,lang,sets,now,guidance)
    warn_tag=status in ("AJUSTEMENT","SUIVI INTERROMPU","CADRAGE SERRÉ","POSITION DE DÉPART")
    badge_bg=(254,243,214) if warn_tag else TEAL_SOFT
    badge_fg=(142,74,8) if warn_tag else TEAL
    badge_text=tr(status,lang)
    badge_w=min(220,p.draw.textlength(badge_text,font=p.font(11,True))/p.sx+22)
    p.rect((914,124,914+badge_w,148),fill=badge_bg,radius=8)
    p.text((925,128),status,11,badge_fg,True)
    end=p.wrap((914,156),title,322,22,TEXT,True,max_lines=2)
    guidance_bottom=p.wrap((914,end+6),body,322,14,MUTED,max_lines=2)
    _draw_angle_gauge(p,analysis,processor,mode,guidance_bottom)
    card_bottom=318
    count=str(processor.rules_engine.session.total_repetitions)
    label="RÉPÉTITIONS"
    if sets is not None:  # the physio's plan: this set's movements out of the set's goal
        count=f"{sets.reps_in_set}/{sets.reps_per_set}"
        label=f"SÉRIE {sets.current_set}/{sets.sets}"
    p.rect((898,453,1036,701),fill=SHADOW,radius=16)
    p.rect((896,450,1034,698),fill=(255,255,255),outline=LINE,radius=16)
    p.text((914,466),label,11,TEAL,True)
    # Keep large rep count clear of the "Counted on return to rest" label.
    p.text((912,492),count,min(80,round(196/max(1,len(count))))/p.text_scale,TEXT,True)
    p.wrap((914,598),"Comptées au retour au repos",112,13,MUTED,max_lines=2)
    if analysis.calibration_progress and mode == "running":
        progress,_=analysis.calibration_progress
    elif analysis.phase == ExercisePhase.HOLD and mode == "running":
        hold=processor.config.timing.min_hold_time_sec
        progress=min(1,analysis.hold_seconds/hold) if hold else 1
    else:
        progress=0
    if progress:
        p.rule(914,658,1018,658,LINE,4)
        p.rule(914,658,914+104*progress,658,TEAL,4)
    if audio_enabled and "indisponible" in audio_status.lower():
        p.wrap((914,670),"Son indisponible. Suivez le texte.",112,12,MUTED,max_lines=2)

    p.rect((26,608,866,658),fill=(242,246,247),outline=LINE,radius=14)
    phases=[("Repos",ExercisePhase.REST),("Lever",ExercisePhase.RISING),
            ("Maintenir",ExercisePhase.HOLD),("Redescendre",ExercisePhase.LOWERING)]
    for index,(name,phase) in enumerate(phases):
        x=34+index*207
        active=(mode == "running" and analysis.phase == phase
                and analysis.status not in ("CALIBRATION","SUIVI PERDU","POSITION A AJUSTER","EPAULES PRETES"))
        if active:
            p.rect((x-4,613,x+184,653),fill=TEAL_SOFT,outline=TEAL,radius=10)
        p.text((x+6,623),f"0{index+1}",12,TEAL if active else FAINT,active)
        p.text((x+35,619),name,17,TEAL if active else MUTED,active)
    result=processor.last_evaluation
    if details:
        values=[]
        for key,label,unit,mult in (("abduction","Bras","°",1),("lean","Tronc","°",1),
                                    ("shrug","Épaule","%",100),("elbow","Coude","°",1)):
            value=analysis.metrics.get(key)
            values.append(f"{label} : {'—' if value is None else f'{value*mult:.0f}{unit}'}")
        p.text((32,674),"   ·   ".join(values),16)
        reference = ("Estimation depuis les épaules" if analysis.angle_reference == "shoulders"
                     else "Angle depuis la verticale" if analysis.angle_reference == "vertical"
                     else "Angle depuis le tronc")
        p.text((32,700),f"{reference} · Caméra {vw}×{vh} · Modèle {processor.config.pose.model} · {fps:.0f} images/s",12,MUTED)
    elif mode == "finished":
        p.text((32,674),f"{count} répétitions comptées. {processor.rules_engine.session.assessed_repetitions} avec des mesures complètes.",16)
    elif result:
        note=("Gardez la tête, les épaules et le coude visibles pour valider."
              if result.status_label == "INDETERMINE"
              else "Mesures dans la zone prévue." if result.is_correct else "Suivez l’ajustement pour le prochain mouvement.")
        p.text((32,674),f"Répétition {result.rep_index} comptée.",16)
        p.wrap((32,701),note,825,13,MUTED,max_lines=1)
    else:
        footer="Levez, maintenez, puis ramenez le bras au repos."
        p.text((32,674),exercise_text(processor).get(footer,footer),16,MUTED)

    if help_visible:
        p.rect((52,152,840,582),fill=BG,outline=LINE)
        p.text((82,175),"Comment faire",27)
        tips=["Willy, votre guide, reste à droite de l’écran et bouge avec vous.",
              "Choisissez le bras suivi en haut de l’écran.",
              "Vue caméra : « Silhouette » (touche G) montre où vous placer et le geste à suivre.",
              "Montrez les deux épaules et le coude du bras suivi.",
              "Commencez, puis gardez le bras baissé quelques instants.",
              "Suivez Willy et le texte : lever, maintenir, redescendre.",
              "« Plein écran » (touche F) agrandit la caméra ; Échap pour revenir.",
              "Faites une pause quand vous en avez besoin. Arrêtez en cas de douleur."]
        # The tips shrink (large text) until all of them fit in the panel ("Revoir la visite" is at the top).
        room=570-235
        size=19
        while size > 12 and sum(min(2,p.lines(tip,684,size))*size*1.4*p.text_scale+20 for tip in tips) > room:
            size-=1
        y=235
        for index,tip in enumerate(tips,1):
            p.text((82,y),f"0{index}",13,FAINT)
            y=p.wrap((120,y-4),tip,684,size,max_lines=2)+20
    big=overlay is not None and overlay.willy_big
    willy_box=WILLY_STAGE_BOX if big else WILLY_BOX
    if big:
        p.rect((446,132,860,602),fill=(236,244,242))
    spotlight=overlay.spotlight if overlay is not None else None
    guide=_draw_willy(canvas,p,willy,analysis,mode,processor,mirror,speaking,willy_box,spotlight)
    if show_controls:  # buttons inside the stage go over the camera; the bars' buttons are in the cached layer
        for button in patient_buttons(mode=mode,arm=processor.arm,audio_enabled=audio_enabled,details=details,
                                      help_visible=help_visible,silhouette=silhouette,language=lang,results=results,
                                      full_camera=full_camera,silhouette_body=current_body()):
            if button.action in IN_STAGE_BUTTONS:
                _button(p,button)
    if overlay is not None:
        _draw_overlay(canvas,p,overlay,guide,willy_box,guidance_bottom=card_bottom)
    return cv2.cvtColor(np.asarray(canvas),cv2.COLOR_RGB2BGR)


# --------------------------------------------------------------------------- full-screen camera
FULL_BG=(12,13,14)          # around the picture, when its shape differs from the window's
PANEL=(16,18,20)            # the translucent panels over the picture
ON_PANEL=(255,255,255)
ON_PANEL_MUTED=(208,212,216)


def _shade(canvas,p,rect,alpha=.76,radius=16):
    """A dark translucent panel over the camera image: its text reads on any picture
    (white on it stays above 7:1 even over a white wall)."""
    x1,y1,x2,y2=p.box(rect)
    x1,y1,x2,y2=max(0,x1),max(0,y1),min(canvas.width,x2),min(canvas.height,y2)
    if x2 <= x1 or y2 <= y1:
        return
    if p.access.high_contrast:
        alpha=max(alpha,.88)
    mask=Image.new("L",(x2-x1,y2-y1),0)
    ImageDraw.Draw(mask).rounded_rectangle((0,0,x2-x1-1,y2-y1-1),radius=max(1,round(radius*p.scale)),
                                           fill=round(255*alpha))
    canvas.paste(Image.new("RGB",mask.size,PANEL),(x1,y1),mask)


def full_video_rect(canvas_size,frame_shape):
    """Where the camera image is drawn in the full-screen view (logical units): as large as it
    fits, centred, never cropped, so the patient sees all that the camera sees."""
    width,height=canvas_size
    vh,vw=frame_shape[:2]
    scale=min(width/vw,height/vh)
    w,h=vw*scale,vh*scale
    return L.Rect(round((width-w)/2),round((height-h)/2),round((width+w)/2),round((height+h)/2))


def _full_spotlight(overlay,buttons):
    """The full view's own button that Willy's line points at (main, Terminer, J'ai mal), if any."""
    spotlight=getattr(overlay,"spotlight",None)
    if spotlight is None:
        return None
    zones={"main_button":("start","pause","resume"),"finish_button":("finish",),"details_button":("hurt",)}
    for zone,actions in zones.items():
        if tuple(spotlight) == tuple(L.TOUR_ZONES[zone]):
            return next((b.bounds for b in buttons if b.action in actions),None)
    return None


def _render_full_camera(camera_frame,analysis,processor,output_size,*,mirror,mode,details,willy,speaking,
                        silhouette,lang,overlay,sets,now,guidance):
    """The camera fills the window (13 Dec): Willy in the bottom-left corner, the
    guidance beside him, the count in the top-right corner and the session's buttons below it."""
    width,height=output_size
    logical=L.full_canvas_size(output_size)
    W,H=logical
    viewport=canvas_viewport(logical,width,height)
    canvas=Image.new("RGB",(width,height),FULL_BG)
    p=_Painter(canvas,viewport,lang)

    video=camera_frame.copy()
    if details and analysis.landmarks:
        draw_skeleton(video,analysis.landmarks,processor.arm,None)
    if mirror:
        video=cv2.flip(video,1)
    guide_text=silhouette_frame(video,analysis,mode,processor,mirror,_SILHOUETTE,lang=lang) if silhouette else None
    x1,y1,x2,y2=p.box(full_video_rect(logical,video.shape))
    vh,vw=video.shape[:2]
    resized=cv2.resize(video,(max(1,x2-x1),max(1,y2-y1)),
                       interpolation=cv2.INTER_AREA if x2-x1 < vw else cv2.INTER_CUBIC)
    canvas.paste(Image.fromarray(cv2.cvtColor(resized,cv2.COLOR_BGR2RGB)),(x1,y1))
    if guide_text is not None:
        _silhouette_labels(p,guide_text,(L.FULL_MARGIN,L.FULL_MARGIN),(W/2,L.FULL_MARGIN))

    # The count, in the top-right corner.
    box=L.full_counter(W)
    _shade(canvas,p,box)
    count=str(processor.rules_engine.session.total_repetitions)
    label="RÉPÉTITIONS"
    if sets is not None:
        count=f"{sets.reps_in_set}/{sets.reps_per_set}"
        label=f"SÉRIE {sets.current_set}/{sets.sets}"
    p.text((box.x0+20,box.y0+16),label,13,ON_PANEL_MUTED,True)
    p.text((box.x0+18,box.y0+30),count,min(84,round(300/max(1,len(count))))/p.text_scale,ON_PANEL)
    p.wrap((box.x0+20,box.y0+132),"Comptées au retour au repos",box.width-40,13,ON_PANEL_MUTED,max_lines=1)
    if analysis.calibration_progress and mode == "running":
        progress,_=analysis.calibration_progress
    elif analysis.phase == ExercisePhase.HOLD and mode == "running":
        hold=processor.config.timing.min_hold_time_sec
        progress=min(1,analysis.hold_seconds/hold) if hold else 1
    else:
        progress=0
    if progress:
        p.rule(box.x0+20,box.y1-18,box.x1-20,box.y1-18,(92,97,102),3)
        p.rule(box.x0+20,box.y1-18,box.x0+20+(box.width-40)*progress,box.y1-18,ON_PANEL,3)

    # The guidance, at the bottom between Willy and the buttons; it grows upward.
    title,body,status=patient_guidance(analysis,mode,processor,lang,sets,now,guidance)
    room=L.full_message(W)
    inner=room.width-44
    ts=p.text_scale
    title_lines=min(2,max(1,p.lines(title,inner,30)))
    body_lines=min(3,p.lines(body,inner,18)) if body else 0
    needed=18+13*1.4*ts+6+title_lines*30*1.4*ts+(8+body_lines*18*1.4*ts if body_lines else 0)+14
    top=max(room.y0,room.y1-needed)
    if mode == "running" and getattr(analysis,"status","") == "CALIBRATION" and (overlay is None or not overlay.bubble):
        loader_rect=L.Rect(room.x0,max(90,round(top-round(69*ts+47)-20)),room.x1,round(top-2))
        _draw_calibration_loader(canvas,p,loader_rect,analysis,lang)
    _shade(canvas,p,(room.x0,top,room.x1,room.y1))
    p.text((room.x0+22,top+16),status,13,ON_PANEL_MUTED,True)
    end=p.wrap((room.x0+22,top+16+13*1.4*ts+4),title,inner,30,ON_PANEL,max_lines=2)
    if body_lines:
        p.wrap((room.x0+22,end+6),body,inner,18,ON_PANEL_MUTED,max_lines=3)

    # The session's buttons, stacked under the count's corner, on the right.
    buttons=patient_buttons(mode=mode,arm=processor.arm,full_view=True,width=W)
    for button in buttons:
        _button(p,button)
    ring=_full_spotlight(overlay,buttons)
    if ring is not None:
        ring_zone(p,ring)

    # Willy, in the bottom-left corner, turned toward the picture; his bubble above the guidance.
    willy_box=L.full_willy_box(W)
    spotlight=None if ring is None else tuple(ring)
    guide=_draw_willy(canvas,p,willy,analysis,mode,processor,mirror,speaking,willy_box,spotlight,toward="R")
    if overlay is not None:
        candidates=[(room.x0,top-12,"bottom-left")]
        draw_bubble(canvas,p,overlay,candidates,willy_point(guide,"mouth",willy_box),width=min(380,room.width),
                    size=19)
    return cv2.cvtColor(np.asarray(canvas),cv2.COLOR_RGB2BGR)
