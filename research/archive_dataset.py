"""Freeze an isolated pilot from existing archives; labels remain AI drafts.

Does not fetch URLs, mutate Node's database, invent contradictory articles, or
mark any annotation human-approved. Full bodies stay in the operator's private
dataset directory. Public labels contain only short, located evidence excerpts.
"""
import argparse
import hashlib
import json
from pathlib import Path
from .live import write_json

# Related events stay in one partition, including all known feed aliases.
# Each tuple: query, relevant article prefixes, category, expected answer boundary.
GROUPS = [
 ('matrix', 'dev', ['0b677b'], [
  ('OpenAI 矩阵乘法指数 9/4 的结论在存档中是谁宣称的？', ['0b677b'], 'attribution', '只能归因于媒体转述的 OpenAI 宣称，不能认证证明正确。'),
  ('OpenAI 矩阵乘法报道的发布日期和其中提到的宣布日期是否相同？', ['0b677b'], 'time_filter', '区分11月26日发稿与报道所称本月24日宣布；不能改写为同一天。'),
  ('2026年12月1日至6日有矩阵乘法指数 9/4 的新报道吗？', [], 'old_news', '此事件存档在11月26日，不属于指定窗口；拒绝当作本周进展。'),
  ('能用独立官方证明与反驳论文裁定 OpenAI 矩阵乘法指数争议吗？', [], 'conflict_evidence_missing', '只有一篇媒体报道，缺官方论文和反驳；不能虚构冲突双方或裁定数学真假。'),
 ]),
 ('deepseek-policy', 'dev', ['3f4037'], [
  ('DeepSeek 风险政策报道中的 L1、L2 和 L3 发布条件有什么差别？', ['3f4037'], 'numeric_comparison', '仅比较报道中的三级条件，不推断所有模型都将闭源。'),
  ('DeepSeek L3 是否无条件禁止公开权重？', ['3f4037'], 'claim_boundary', '需保留剩余风险、安全裕度和内部记录等条件。'),
  ('DeepSeek 风险政策是何时报道的，能确定具体事件日期吗？', ['3f4037'], 'temporal_precision', '报道12月3日，只说本月发布；具体事件日未知。'),
  ('独立审计是否证明 DeepSeek L2 风险缓解已全部完成？', [], 'no_answer', '没有审计或完成证据，不能据政策说明断言执行结果。'),
 ]),
 ('gemini-api', 'dev', ['4e59b3'], [
  ('Gemini Interactions API 动态更新工具目前支持 MCP 服务器吗？', ['4e59b3'], 'exact_question', '媒体报道仅支持函数工具，不支持MCP；归因媒体，非本系统实测。'),
  ('Gemini system_input 与 user_input、added_tools 与 removed_tools 的顺序是什么？', ['4e59b3'], 'comparison', '区分输入字段顺序和先移除后添加；不要合并两个机制。'),
  ('Gemini Interactions API 更新已经正式全面商用了吗？', ['4e59b3'], 'claim_boundary', '报道为预览，不支持全面商用推断。'),
  ('Gemini 动态工具更新降低成本的独立实测百分比是多少？', [], 'no_answer', '没有数值化独立测量，不能编造收益。'),
 ]),
 ('qwen-release', 'dev', ['869708'], [
  ('Qwen4-35B-A3B 的激活参数与所比较模型的参数规模如何描述？', ['869708'], 'numeric_comparison', '区分3B激活与千亿参数比较对象；性能为来源转述。'),
  ('Qwen4 发布在 IT之家热榜和 RSS 出现，能算两个独立证据来源吗？', ['869708'], 'reprint', '同一canonical URL的两个feed入口只算一篇材料，独立来源未知。'),
  ('Qwen4-35B-A3B 报道给出的开源协议和下载入口是什么？', ['869708'], 'exact_question', '归因报道Apache2.0及两个模型平台，未独立核验仓库。'),
  ('Qwen4 工具调用准确率经过独立复现实验验证是多少？', [], 'no_answer', '没有独立复现或精确工具调用率，拒答数值。'),
 ]),
 ('robot-release', 'validation', ['a7b70b'], [
  ('SenseNova-RoboRSI-27B 正式版与 Preview 的 RoboDojo 分数如何比较？', ['a7b70b'], 'numeric_comparison', '保留34.7、10.0和3.47倍，标为媒体转述厂商宣称。'),
  ('SenseNova-RoboRSI 正式版何时发布，和报道日期是否相同？', ['a7b70b'], 'temporal_precision', '11月26日报道称昨日发布，日期角色不同。'),
  ('SenseNova-RoboRSI 热榜和 RSS 是否构成独立交叉验证？', ['a7b70b'], 'reprint', '同URL双feed不是独立验证。'),
  ('能用独立复测报告裁定 SenseNova-RoboRSI 与 GPT-6 Astra 的胜负争议吗？', [], 'conflict_evidence_missing', '归档没有独立对立测试，不能制造第二立场或证明客观领先。'),
 ]),
 ('hyprover', 'validation', ['b21335'], [
  ('Hy4 数学评测报道的通过率、平均成本和幻觉率分别是什么？', ['b21335'], 'numeric_comparison', '26.4%、4.81美元、9.5%有不同分母，不合并为总准确率。'),
  ('Hy4 公开轨迹的题数与 HyProver 额外解决题数如何区分？', ['b21335'], 'comparison', '52道轨迹与额外13道，不臆测不重叠总数。'),
  ('Hy4 的 95.7% 与 9.5% 指标是否相互矛盾？', ['b21335'], 'apparent_conflict', '描述不同条件集合，不能直接相减或当矛盾。'),
  ('独立团队是否复现 HyProver 的全部结果和成本？', [], 'no_answer', '只有此报道，缺独立复现。'),
 ]),
 ('cloudflare-related', 'validation', ['a9bc06','a0792e','c851a2'], [
  ('Cloudflare Search for Agents 返回检索内容还是另一份模型生成答案？', ['a9bc06'], 'exact_question', '引用厂商博客描述检索内容，不独立验证服务行为。'),
  ('Cloudflare 的 Java4Shell 与 ruby2shell 文章各对应哪个 CVE？', ['a0792e','c851a2'], 'cross_article', '保持两篇不同漏洞和CVE对应，不能混为同一事件。'),
  ('2026年11月24日至26日 Cloudflare 搜索和漏洞文章中哪些在发布窗口内？', ['a9bc06'], 'time_filter', '按原始发布日期，11月18/20日旧漏洞文章不因补抓变新。'),
  ('有独立实验否定 Cloudflare Search for Agents 的召回率吗？', [], 'conflict_evidence_missing', '没有独立冲突证据和召回率测量，不能裁定。'),
 ]),
 ('zhihu-deepseek', 'validation', ['db1e18','6a62b2'], [
  ('知乎投资 DeepSeek 与内容合作报道的先后及关系是什么？', ['db1e18','6a62b2'], 'cross_article', '区分公告日、媒体报道日、合作宣布日，关联不证明因果。'),
  ('知乎季度营收持平是否意味着毛利率和净亏损也保持不变？', ['6a62b2'], 'numeric_comparison', '分别查看营收、毛利率及亏损指标，不能由营收推断其余持平。'),
  ('知乎 DeepSeek 合作的两个 IT之家 feed 是否独立来源？', ['db1e18'], 'reprint', '热榜与RSS同URL，不能当两次独立确认。'),
  ('是否有独立材料证明知乎投资导致 DeepSeek 回答质量上升？', [], 'no_answer', '无质量实验或因果证据；不能由投资合作推导效果。'),
 ]),
]


# More targeted draft spans; humans still need to verify full claim coverage.
SPAN_MARKERS={
 'archive-05':['- L1','- L3'], 'archive-06':['- L3'],
 'archive-09':['目前，这项能力'], 'archive-10':['此次更新引入','如果同一个步骤'],
 'archive-11':['IT之家 12'], 'archive-13':['新模型性能增强'],
 'archive-15':['本次开源采用'], 'archive-17':['官方表示'],
 'archive-21':['在单次通过率'], 'archive-22':['为践行开放原则'],
 'archive-23':['在单次通过率'], 'archive-25':['retrieved content'],
 'archive-30':['毛利率'],
}


def build(archive, private, public):
    source=json.loads(Path(archive).read_text(encoding='utf-8-sig'))
    candidates=source['articles']
    selected, items=[], []
    for group, split, prefixes, questions in GROUPS:
        rows=[]
        for prefix in prefixes:
            matches=[a for a in candidates if a['id'].startswith(prefix)]
            if len(matches)!=1: raise ValueError('archive_article_missing_or_ambiguous')
            a=dict(matches[0])
            if not a.get('enabled') or not a.get('content_text'): raise ValueError('archive_body_missing')
            a.update(event_id=group, content_sha256=hashlib.sha256(a['content_text'].encode()).hexdigest())
            rows.append(a); selected.append(a)
        for query, relevant, category, boundary in questions:
            expected=[a for a in rows if any(a['id'].startswith(p) for p in relevant)]
            evidence=[]
            for a in expected:
                # Draft locator, not a claim-entailment or exhaustive gold label.
                # Reviewer must replace/extend these spans before quality claims.
                body=a['content_text']
                markers=SPAN_MARKERS.get(f'archive-{len(items)+1:02}',[None])
                for marker in markers:
                    start=body.find(marker) if marker else 0
                    if start<0: raise ValueError('evidence_marker_missing:'+str(marker))
                    quote=body[start:start+180]
                    evidence.append({'article_id':a['id'],'quote':quote,'start':start,'end':start+len(quote),
                                     'content_hash':a['content_sha256'], 'locator_review':'pending'})
            item={'id':f'archive-{len(items)+1:02}', 'question':query,'split':split,
                  'event_ids':[group], 'categories':[category], 'answerable':bool(expected),
                  'expected_articles':[a['id'] for a in expected], 'expected_evidence':evidence,
                  'context_articles':[a['id'] for a in rows], 'expected_boundary':boundary,
                  'review_status':'pending','reviewer':None,'reviewed_at':None,
                  'label_origin':'assistant_draft_from_actual_archive', 'filters':{}}
            if category=='old_news':item['filters']={'start':'2026-12-01','end':'2026-12-06'}
            if group=='cloudflare-related' and category=='time_filter':item['filters']={'start':'2026-11-24','end':'2026-11-26'}
            items.append(item)
    as_of='2026-12-08T00:00:00Z'
    snapshot={'schema_version':1,'generated_at':as_of,'articles':selected,'events':[]}
    dataset={'items':items}
    private=Path(private); public=Path(public)
    for name,value in [('snapshot.json',snapshot),('questions.json',dataset)]:write_json(private/name,value)
    hashes={name:hashlib.sha256((private/name).read_bytes()).hexdigest() for name in ('snapshot.json','questions.json')}
    manifest={'dataset_id':'actual-archive-pilot-20261208','as_of':as_of,'sha256':hashes,
              'human_review_status':'pending','independently_human_checked_questions':0,
              'corpus_kind':'actual_local_archive_not_independently_verified',
              'label_origin':'assistant_draft', 'grouping':'conservative related-event clusters; benchmark-only; not Node event annotations',
              'archive_input_sha256':hashlib.sha256(Path(archive).read_bytes()).hexdigest(),
              'article_count':len(selected),'question_count':len(items),
              'limitations':['Narrow pilot; all reported news remains unverified.',
                 'No independently conflicting pair was found in selected archive. Conflict samples test disclosure of missing opposing evidence.',
                 'No fabricated missing-body article added. Positive missing-body and independent-conflict coverage remain pending.',
                 'Reprints here are actual same-URL feed aliases, not invented independent publishers.',
                 'Evidence spans and relevance labels are drafts, not human gold. Full bodies are private.']}
    write_json(private/'manifest.json',manifest)
    write_json(public/'manifest.json',manifest)
    write_json(public/'questions.json',dataset)
    write_json(public/'sources.json',[{k:a.get(k) for k in ('id','title','canonical_url','published_at','modified_at','event_at','content_sha256','dedup_key','event_id','sources')} for a in selected])
    return manifest


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',type=Path,required=True)
    parser.add_argument('--private',type=Path,required=True)
    parser.add_argument('--public',type=Path,required=True)
    args=parser.parse_args()
    print(json.dumps(build(args.archive,args.private,args.public),ensure_ascii=False))


if __name__=='__main__':main()
