"""Fictional local tutorial. Does not consume any evaluation inputs."""
from pathlib import Path
import sys
import pptx
from pptx.util import Pt
from workshop import put,sha


def make(root):
    root.mkdir(parents=True,exist_ok=False)
    template=root/'theme.pptx'
    d=pptx.Presentation()
    # Custom title box and expendable sample slide.
    slot=d.slide_layouts[1].placeholders[0]
    slot.left,slot.top,slot.width,slot.height=Pt(44),Pt(12),Pt(640),Pt(90)
    d.slides.add_slide(d.slide_layouts[1]).shapes.title.text='Example only'
    d.save(template)
    quote='We recorded 8 specimens in batch A and 10 in batch B. No strength tests were conducted.'
    source=root/'source.txt'
    source.write_text(quote, encoding='utf8')
    common={'refs':['log']}
    def page(title,body,notes,next_page):
        return dict(common,layout=1,claim=title,seconds=20,notes=notes,transition=next_page,
                    uncertainty='No strength measurements.',
                    items=[dict(common,idx=0,text=title),dict(common,idx=1,text=body)])
    put(root/'plan.json',{'case_id':'toy','mode':'new','template':template.name,
        'template_sha256':sha(template.read_bytes()),'audience':'Lab group',
        'budget_seconds':45,'min_pages':2,'max_pages':2,
        'evidence':{'log':{'file':source.name,'quote':quote,'locator':'Fictional specimen log, line 1'}},
        'pages':[page('Which batch has more specimens?','Batch A and batch B\nSource: specimen log',
                      'Ask which comparison the available record can support.','Read the two counts together.'),
                 page('Batch B has two more specimens','Batch A: 8 specimens\nBatch B: 10 specimens\nStrength was not measured.\nSource: specimen log',
                      'Subtract the count in A from the count in B. This is a count difference, not an effect estimate.',
                      'Close by asking what a strength comparison would require.')]})
if __name__=='__main__':
    make(Path(sys.argv[1]))
