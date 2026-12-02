"""Render a one-page visual argument from a paper-derived brief."""
import argparse
import math
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

from matplotlib import patches
from case_result import finish
from figure import plt, read, save

INK = "#19364A"
BLUE = "#265F89"
TEAL = "#18796D"
MUTED = "#506574"


def visual(ax, item, origin):
    """Draw in local panel coordinates, x and y in [0,1] from the lower left."""
    kind = item["kind"]
    color = item.get("color", BLUE)
    artists = []
    if kind == "text":
        artists.append(ax.text(*item["at"], item["text"], va="center", ha=item.get("align","center"),
                               fontsize=item.get("size", 10), weight=item.get("weight","normal"), color=color))
    elif kind in ("box", "ellipse"):
        x, y, w, h = item["box"]
        fill = item.get("fill", "none")
        patch = (patches.Rectangle((x,y),w,h) if kind == "box"
                 else patches.Ellipse((x+w/2,y+h/2),w,h))
        patch.set(facecolor=fill, edgecolor=color, linewidth=1.45)
        artists.append(ax.add_patch(patch))
    elif kind in ("path", "arrow"):
        points = item["points"]
        if kind == "arrow":
            artists.append(ax.add_patch(patches.FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>",
                                                                mutation_scale=12, color=color, linewidth=1.45)))
            points = points[:-1]
        if len(points) > 1:
            artists.extend(ax.plot(*zip(*points), color=color, linewidth=1.45))
    elif kind == "matrix":
        x,y,w,h = item["box"]
        rows, cols = item["rows"], item["columns"]
        for j in range(cols+1):
            at=x+w*j/cols
            artists.extend(ax.plot([at,at],[y,y+h],color=color,lw=1))
        for i in range(rows+1):
            at=y+h*i/rows
            artists.extend(ax.plot([x,x+w],[at,at],color=color,lw=1))
    elif kind == "network":
        points = item["points"]
        for a,b in item["links"]:
            artists.extend(ax.plot(*zip(points[a],points[b]),color=item.get("line_color","#8FA7AA"),lw=1.15))
        for i,(x,y) in enumerate(points):
            fill = item["colors"][i] if "colors" in item else color
            artists.append(ax.plot(x,y,"o",ms=item.get("point_size",7),mec="white",mew=.8,mfc=fill)[0])
    elif kind == "image":
        x,y,w,h = item["box"]
        artists.append(ax.imshow(plt.imread(origin/item["path"]),extent=(x,x+w,y,y+h),aspect="equal"))
    else:
        raise ValueError(f"unsupported visual mark {kind!r}")
    return artists


def quantitative(ax, chart, bind, sources):
    axis = chart["axis"]
    lo, hi = axis["domain"]
    if not hi > lo:
        raise ValueError("axis requires an increasing numeric domain")
    rows = chart["rows"]
    if not rows:
        raise ValueError("quantitative panel requires measured rows")
    for index,row in enumerate(rows):
        y = len(rows)-1-index
        color = row.get("color", TEAL)
        if "range" in row:
            values = row["range"]
            if len(values) != 2 or values[1] < values[0] or not row.get("meaning"):
                raise ValueError("each interval needs ordered endpoints and their source meaning")
            marks = ax.plot(values, [y,y], color=color, linewidth=4, solid_capstyle="round")
            marks += ax.plot(values, [y,y], "o", ms=5, color=color)
        else:
            values = [row["value"]]
            marks = ax.plot(values, [y], "o", ms=8, color=color)
        if any(not math.isfinite(v) or not lo<=v<=hi for v in values):
            raise ValueError(f"{row['id']} outside the declared axis")
        marks.append(ax.text(lo, y+.22, row["label"], color=INK, fontsize=9, va="bottom"))
        bind(row["id"], row.get("sources",sources), marks, row)
    ax.set(xlim=(lo,hi),ylim=(-.4,len(rows)-.2),yticks=[],xlabel=axis["label"])
    ax.set_xticks(axis.get("ticks",[lo,hi]))
    ax.spines[["left","right","top"]].set_visible(False)
    ax.tick_params(axis="x",labelsize=8)
    ax.xaxis.label.set(size=9,color=MUTED)
    if "reference" in axis:
        ref=axis["reference"]
        line=ax.vlines(ref["value"], -.36, len(rows)-.89, ls="--",lw=.85,color=MUTED,zorder=0)
        bind(ref["id"],ref.get("sources",sources),[line],ref)


def deliver(args):
    brief=read(args.brief)
    panels=brief["panels"]
    if not 2<=len(panels)<=4:
        raise ValueError("use two to four scientific panels")
    evidence=brief["evidence"]
    width,height=brief.get("size_mm",[220,111])
    fig=plt.figure(figsize=(width/25.4,height/25.4),facecolor="white")
    ledger={}
    tagged={}
    def bind(identifier,refs,artists,detail):
        if identifier in ledger or not refs or any(ref not in evidence for ref in refs):
            raise ValueError(f"duplicate object or unresolved evidence: {identifier}")
        parts=[]
        for i,artist in enumerate(artists):
            name=identifier if i==0 else f"{identifier}-part-{i+1}"
            if name in tagged:
                raise ValueError(f"duplicate SVG ID {name}")
            artist.set_gid(name)
            parts.append(name)
            tagged[name]=refs
        ledger[identifier]={"sources":refs,"svg_ids":parts,"meaning":detail}
    def label(item, x, y, size, available=.92, **kwargs):
        art=fig.text(x,y,item["text"],fontsize=item.get("size",size),color=kwargs.pop("color",INK),
                     va="top",**kwargs)
        renderer=fig.canvas.get_renderer()
        max_pixels=available*fig.bbox.width
        lines=[]
        for paragraph in item["text"].split("\n"):
            words=paragraph.split(" ") if " " in paragraph else list(paragraph)
            joiner=" " if " " in paragraph else ""
            line=""
            for word in words:
                proposed=joiner.join([line,word]) if line else word
                length=renderer.get_text_width_height_descent(proposed,art.get_fontproperties(),False)[0]
                if line and length>max_pixels:
                    lines.append(line)
                    line=word
                else:
                    line=proposed
            lines.append(line)
        art.set_text("\n".join(lines))
        bind(item["id"],item["sources"],[art],item["text"])
    label(brief["title"],.04,.95,20,weight="bold")
    if "subtitle" in brief:
        label(brief["subtitle"],.041,.835,10,color=MUTED)
    weights=[p.get("weight",1) for p in panels]
    left,gap=.04,.045
    for panel,weight in zip(panels,weights):
        frac=(.92-gap*(len(panels)-1))*weight/sum(weights)
        refs=panel["sources"]
        label({"id":panel["id"],"sources":refs,"text":panel["heading"]},left,.715,12,available=frac,weight="bold",color=BLUE)
        if "chart" in panel:
            ax=fig.add_axes([left+.012,.435,frac-.029,.18])
            quantitative(ax,panel["chart"],bind,refs)
        else:
            ax=fig.add_axes([left,.375,frac,.285],xlim=(0,1),ylim=(0,1),frameon=False)
            ax.set_axis_off()
            for item in panel["marks"]:
                bind(item["id"],item.get("sources",refs),visual(ax,item,args.brief.parent),item)
        if "caption" in panel:
            label({"id":panel["id"]+"-caption","sources":refs,"text":panel["caption"]},left,.295,9,available=frac)
        left+=frac+gap
    label(brief["takeaway"],.04,.16,12,weight="bold")
    label(brief["citation"],.04,.069,8,color=MUTED)
    fig.canvas.draw()
    renderer=fig.canvas.get_renderer()
    outside=[art.get_gid() for art in [*fig.texts,*[text for ax in fig.axes for text in ax.texts]]
             if not fig.bbox.contains(*art.get_window_extent(renderer).p0)
             or not fig.bbox.contains(*art.get_window_extent(renderer).p1)]
    out=args.out.resolve()
    out.mkdir(parents=True,exist_ok=True)
    names={"svg":"figure.svg","pdf":"figure.pdf","png":"figure.png","source":"figure-source.json",
           "evidence":"evidence-map.json",**brief.get("files",{})}
    for name in names.values():
        (out/name).parent.mkdir(parents=True,exist_ok=True)
    dpi=brief.get("dpi",300)
    for fmt in ("svg","pdf","png"):
        fig.savefig(out/names[fmt],format=fmt,dpi=dpi)
    plt.close(fig)
    # Use the original namespace declarations and attach evidence to actual SVG groups.
    from edit_svg import read_svg
    svg=read_svg(out/names["svg"])
    for element in svg.getroot().iter():
        refs=tagged.get(element.get("id"))
        if refs:
            element.set("data-evidence"," ".join(refs))
    svg.write(out/names["svg"],encoding="utf-8",xml_declaration=True)
    for panel in panels:
        for mark in panel.get("marks",[]):
            if mark["kind"]=="image":
                src=(args.brief.parent/mark["path"]).resolve()
                target=out/"assets"/(mark["id"]+src.suffix)
                target.parent.mkdir(exist_ok=True)
                if src!=target.resolve():
                    shutil.copyfile(src,target)
                import os
                mark["path"]=Path(os.path.relpath(target,(out/names["source"]).parent)).as_posix()
    save(out/names["source"],brief)
    save(out/names["evidence"],{"evidence":evidence,"elements":ledger,"size_mm":[width,height],"dpi":dpi,
                                "labels_outside_page":outside})
    if args.case:
        fields=read(args.fields) if args.fields else {}
        if outside:
            fields["status"]="partial"
            fields.setdefault("exceptions",[]).append({"labels_outside_page":outside})
        fields.setdefault("changes",[])
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as temp:
            payload=Path(temp)/"fields.json"
            save(payload,fields)
            return finish(SimpleNamespace(case=args.case,out=out,fields=payload,export=[names["pdf"],names["png"]],
                         source=names["svg"],evidence=names["evidence"],record=[],audit=[]))
    return 0


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("brief",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--case",type=Path)
    parser.add_argument("--fields",type=Path)
    raise SystemExit(deliver(parser.parse_args()))
