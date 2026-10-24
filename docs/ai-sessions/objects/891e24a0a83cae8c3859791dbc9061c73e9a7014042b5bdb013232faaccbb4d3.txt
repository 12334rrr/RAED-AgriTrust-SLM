"""One bounded official-entry check per source family; no corpus crawl or login."""
from __future__ import annotations
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import sys
import urllib.request
import urllib.error
ROOT=Path(__file__).resolve().parents[1]
SOURCES=[
('local','本机存量','local',None,'本仓库manifest与恢复计划'),
('wikipedia','多语维基百科','global','https://wikitech.wikimedia.org/wiki/MediaWiki_Content_File_Exports','zh/en current 2026-10-01'),
('wikidata','Wikidata及教材','global','https://www.wikidata.org/wiki/Wikidata:Licensing','CC0仅结构化实体'),
('baidu','百度及商业百科','CN','https://m.baidu.com/usrprofile?action=agreement&page=copy','缺本项目批量获取/训练授权'),
('agris','FAO AGRIS','global','https://www.fao.org/agris/download','元数据与全文分开'),
('fao-knowledge','FAO知识库','global','https://knowledge.fao.org/','逐文档许可'),
('faostat','统计与水资源','global','https://www.fao.org/faostat/en/','table/observation,非R1正文'),
('agrovoc','AGROVOC术语','global','https://agrovoc.fao.org/','entity_relation,非R1正文'),
('doaj','DOAJ','global','https://doaj.org/docs/public-data-dump/','dump需个案批准；metadata非全文'),
('openalex','OpenAlex/Crossref/Unpaywall','global','https://help.openalex.org/api/authentication/','无需key基本查询与需key规模分页分开'),
('pmc','PMC/Europe PMC','global','https://pmc.ncbi.nlm.nih.gov/tools/pmcaws/','当前S3逐篇许可'),
('usda','USDA PubAg/数据','US','https://data.nal.usda.gov/','逐资产许可'),
('cgiar','CGIAR/CGSpace','global','https://cgspace.cgiar.org/','逐机构逐文档许可'),
('extension','大学农技推广','US','https://extension.umn.edu/','逐文档许可与适用地域'),
('plantwise','CABI/Plantwise/EPPO','global','https://www.cabi.org/terms-and-conditions/','NC/ND/SA按内容分区'),
('china-agritech','农业农村部/地方农技','CN','https://www.moa.gov.cn/','南疆棉花小麦林果设施蔬菜单列；既有400网页重处理'),
('china-science','农业科学院/高校/数据中心','CN','https://www.caas.cn/','开放入口不等于获准全量下载'),
('icama','中国登记农药标签','CN','https://www.icama.org.cn/','国内完整有效标签尚缺'),
('epa','EPA/国际登记标签','US','https://www.epa.gov/pesticide-labels/pesticide-product-label-system-ppls-more-information','当前与历史、国外与国内适用分开'),
('jmpr','FAO/WHO JMPR/Codex','global','https://www.fao.org/food-safety/scientific-advice/jmpr/en/','ADI/MRL非田间施用标签'),
('gbif','GBIF/物种资源','global','https://www.gbif.org/terms','记录级许可与观测质量'),
('zenodo','Zenodo/Dryad/Figshare/Dataverse','global','https://developers.zenodo.org/','条目与文件许可'),
('hf','HF/GitHub/Kaggle农业集','global','https://huggingface.co/datasets','原发布者、来源链、固定revision；不上传私有材料'),
('power','气象/土壤/遥感/灌溉','global','https://power.larc.nasa.gov/docs/services/api/','类型化时序/空间资产；不凑R1'),
('other-languages','其他国家地区与语种','global','https://www.fao.org/countryprofiles/en/','未覆盖国家/语种目录，非已获取承诺'),
]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--run-id',required=True)
    args=ap.parse_args()
    interim=ROOT/'data/interim'/args.run_id;interim.mkdir(parents=True,exist_ok=True)
    out=ROOT/'data/manifests'/args.run_id/'source-catalog.json'
    if out.exists():raise FileExistsError('Immutable discovery snapshot exists')
    rows=[]
    for sid,family,region,url,note in SOURCES:
        row=dict(source_id=sid,source_family_name=family,country_or_region=region,
            official_entry_url=url,discovered_at=datetime.now(timezone.utc).isoformat(),
            rights={k:'unknown' for k in ['download','index','train','distill','redistribute','external_teacher']},
            review_method='unresolved',human_review_performed=False,status='discovered',
            expected_objects=None,expected_bytes=None,coverage_targets=['global agriculture','南疆棉花','南疆小麦','南疆林果','南疆设施蔬菜'],
            blocker=note,next_action='版本、范围、逐用途许可及对象manifest核验')
        if url:
            try:
                with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'RAED-AgriTrust-SLM/1.0 (official public entry discovery)'}),timeout=20) as r:
                    body=r.read(2**20+1)
                    row.update(http_status=r.status,final_url=r.geturl(),access_checked_at=datetime.now(timezone.utc).isoformat(),
                        status='access_checked',response_truncated=len(body)>2**20)
                    p=interim/('_entry-'+sid+'.bin');p.write_bytes(body)
                    row['access_evidence']={'path':p.relative_to(ROOT).as_posix(),'sha256':hashlib.sha256(body).hexdigest(),'bytes':len(body)}
            except urllib.error.HTTPError as exc:
                row.update(http_status=exc.code,status='blocked_by_access' if exc.code in (401,403,429) else 'failed',error_type='HTTPError',access_checked_at=datetime.now(timezone.utc).isoformat())
            except (OSError,ValueError) as exc:
                row.update(status='blocked_by_access',error_type=type(exc).__name__,access_checked_at=datetime.now(timezone.utc).isoformat())
        if sid=='baidu':row.update(status='blocked_by_rights',blocker='未取得本项目对应批量获取/训练许可；不抓取百科正文')
        if sid=='local':row.update(status='access_checked',rights={k:'unknown' for k in row['rights']})
        rows.append(row)
        print(json.dumps({'source_id':sid,'status':row['status'],'http':row.get('http_status')},ensure_ascii=False),flush=True)
    out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(json.dumps({'schema_version':'global-source-catalog-v1','run_id':args.run_id,'sources':rows,'notice':'访问调查不授予语料获取或其他用途权利；实际执行计划另存'},ensure_ascii=False,indent=2)+'\n')

if __name__=='__main__':main()
