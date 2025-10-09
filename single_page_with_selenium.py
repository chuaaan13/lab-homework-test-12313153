"""
使用 Selenium 模拟浏览器获取文章信息（简化版）
需要先安装: pip install selenium webdriver-manager
"""

import json
import time
import re
import requests

try:
    from selenium import webdriver
    from selenium.webdriver.common.by import By
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    SELENIUM_AVAILABLE = True
except ImportError:
    SELENIUM_AVAILABLE = False
    print("⚠️  Selenium 未安装")
    print("请运行: pip install selenium webdriver-manager")

def get_metadata_from_crossref(doi):
    """从Crossref API获取基本元数据"""
    print(f"{'='*60}")
    print("【步骤 1/2】从 Crossref API 获取元数据")
    print(f"{'='*60}\n")
    
    article_info = {
        'doi': doi,
        'url': f"https://doi.org/{doi}",
        'title': '',
        'authors': [],
        'year': '',
        'journal': '',
        'volume': '',
        'issue': '',
        'page': '',
        'abstract': '',
        'keywords': []
    }
    
    try:
        crossref_url = f"https://api.crossref.org/works/{doi}"
        response = requests.get(crossref_url, timeout=10)
        
        if response.status_code == 200:
            data = response.json()
            if 'message' in data:
                item = data['message']
                
                article_info['title'] = item.get('title', [''])[0] if item.get('title') else ''
                article_info['authors'] = [
                    f"{author.get('given', '')} {author.get('family', '')}".strip() 
                    for author in item.get('author', []) if 'family' in author
                ]
                article_info['year'] = str(item.get('published-print', {}).get('date-parts', [[0]])[0][0]) \
                    if 'published-print' in item else \
                    str(item.get('published-online', {}).get('date-parts', [[0]])[0][0])
                article_info['journal'] = item.get('container-title', [''])[0] if item.get('container-title') else ''
                article_info['volume'] = str(item.get('volume', ''))
                article_info['issue'] = str(item.get('issue', ''))
                article_info['page'] = str(item.get('page', ''))
                
                print(f"✓ 成功获取元数据")
                print(f"  标题: {article_info['title'][:80]}...")
                print(f"  作者: {', '.join(article_info['authors'][:3])}...")
                print(f"  卷期页: Vol.{article_info['volume']}, No.{article_info['issue']}, pp.{article_info['page']}")
        else:
            print(f"✗ Crossref API 返回错误: {response.status_code}")
    
    except Exception as e:
        print(f"✗ 错误: {e}")
    
    time.sleep(1)
    return article_info

def get_abstract_keywords_with_selenium(doi, article_info):
    """使用Selenium获取摘要和关键词"""
    
    if not SELENIUM_AVAILABLE:
        print("❌ 无法使用Selenium")
        return article_info
    
    print(f"\n{'='*60}")
    print("【步骤 2/2】使用 Selenium 获取摘要和关键词")
    print(f"{'='*60}\n")
    
    # 配置Chrome选项
    chrome_options = Options()
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    chrome_options.add_argument('user-agent=Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')
    
    driver = None
    
    try:
        print("启动浏览器...")
        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)
        
        # 隐藏webdriver属性
        driver.execute_cdp_cmd('Network.setUserAgentOverride', {
            "userAgent": 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'
        })
        driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
        
        # 访问页面
        url = f"https://www.tandfonline.com/doi/full/{doi}"
        print(f"访问文章页面...")
        driver.get(url)
        time.sleep(5)  # 等待页面加载
        
        print("提取摘要和关键词...\n")
        
        # 提取摘要
        abstract_found = False
        
        # 方法1: abstractSection
        try:
            abstract_elements = driver.find_elements(By.CSS_SELECTOR, '.abstractSection p, .abstract p')
            if abstract_elements:
                abstract_text = ' '.join([elem.text.strip() for elem in abstract_elements if elem.text.strip()])
                if abstract_text:
                    article_info['abstract'] = abstract_text
                    abstract_found = True
                    print(f"  ✓ 摘要: 成功获取 ({len(abstract_text)} 字符)")
        except:
            pass
        
        # 方法2: hlFld-Abstract
        if not abstract_found:
            try:
                abstract_elements = driver.find_elements(By.CSS_SELECTOR, '.hlFld-Abstract')
                if abstract_elements:
                    abstract_text = abstract_elements[0].text.strip()
                    abstract_text = re.sub(r'^(ABSTRACT|Abstract)[:\s]*', '', abstract_text)
                    if abstract_text:
                        article_info['abstract'] = abstract_text
                        abstract_found = True
                        print(f"  ✓ 摘要: 成功获取 ({len(abstract_text)} 字符)")
            except:
                pass
        
        if not abstract_found:
            print(f"  ✗ 摘要: 未能提取")
        
        # 提取关键词
        keywords_found = False
        
        # 方法1: 从meta标签提取
        try:
            keywords_meta = driver.find_element(By.CSS_SELECTOR, 'meta[name="keywords"], meta[name="dc.Subject"]')
            if keywords_meta:
                keywords_str = keywords_meta.get_attribute('content')
                if keywords_str:
                    keywords = [kw.strip() for kw in keywords_str.split(',') if kw.strip()]
                    if len(keywords) == 1 and ';' in keywords[0]:
                        keywords = [kw.strip() for kw in keywords[0].split(';') if kw.strip()]
                    if keywords:
                        article_info['keywords'] = keywords
                        keywords_found = True
                        print(f"  ✓ 关键词: 成功获取 ({len(keywords)} 个)")
        except:
            pass
        
        # 方法2: 从页面元素提取
        if not keywords_found:
            try:
                keyword_elements = driver.find_elements(By.CSS_SELECTOR, '.keywords a, .keyword a, .hlFld-KeywordText a')
                if keyword_elements:
                    keywords = [kw.text.strip() for kw in keyword_elements if kw.text.strip()]
                    if keywords:
                        article_info['keywords'] = keywords
                        keywords_found = True
                        print(f"  ✓ 关键词: 成功获取 ({len(keywords)} 个)")
            except:
                pass
        
        if not keywords_found:
            print(f"  ✗ 关键词: 未能提取")
        
        print(f"\n✓ 提取完成")
        
    except Exception as e:
        print(f"\n❌ 错误: {e}")
    
    finally:
        if driver:
            driver.quit()
    
    return article_info

def save_to_json(article_info, filename='selenium_article.json'):
    """保存到JSON文件"""
    with open(filename, 'w', encoding='utf-8') as f:
        json.dump(article_info, f, ensure_ascii=False, indent=4)
    print(f"\n✓ 已保存到: {filename}")

def print_summary(article_info):
    """打印摘要"""
    print(f"\n{'='*60}")
    print("文章信息摘要")
    print(f"{'='*60}")
    print(f"标题: {article_info['title']}")
    print(f"作者: {', '.join(article_info['authors'])}")
    print(f"年份: {article_info['year']}")
    print(f"期刊: {article_info['journal']}")
    print(f"卷期页: Vol.{article_info['volume']}, No.{article_info['issue']}, pp.{article_info['page']}")
    
    if article_info['abstract']:
        print(f"\n摘要: ✓ ({len(article_info['abstract'])} 字符)")
        print(f"  {article_info['abstract'][:150]}...")
    else:
        print(f"\n摘要: ✗")
    
    if article_info['keywords']:
        print(f"\n关键词: ✓ ({len(article_info['keywords'])} 个)")
        print(f"  {', '.join(article_info['keywords'])}")
    else:
        print(f"\n关键词: ✗")
    
    print(f"{'='*60}")

def main():
    if not SELENIUM_AVAILABLE:
        return
    
    doi = "10.1080/07421222.2025.2520170"
    
    print("\n")
    print("="*60)
    print("文章信息爬取工具（Selenium版）")
    print("="*60)
    print()
    
    # 步骤1: 从Crossref获取元数据
    article_info = get_metadata_from_crossref(doi)
    
    # 步骤2: 使用Selenium获取摘要和关键词
    article_info = get_abstract_keywords_with_selenium(doi, article_info)
    
    if article_info:
        # 打印摘要
        print_summary(article_info)
        
        # 保存文件
        filename = 'selenium_article_2025_2520170.json'
        save_to_json(article_info, filename)
        
        print(f"\n✓ 完成！")

if __name__ == "__main__":
    main()
