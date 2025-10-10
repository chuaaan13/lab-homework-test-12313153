import json
import time
import random
from bs4 import BeautifulSoup
from urllib.parse import urljoin
from playwright.sync_api import sync_playwright

class TandfonlineCrawler:
    def __init__(self, journal_url, output_file='articles.json'):
        self.journal_url = journal_url
        self.output_file = output_file
        self.articles_data = []
        self.USER_AGENTS = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 11.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/118.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:119.0) Gecko/20100101 Firefox/119.0",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_1) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.1 Safari/605.1.15",
            "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_6) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Safari/605.1.15",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/119.0.0.0 Safari/537.36 Edg/119.0.0.0",
            "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/116.0.0.0 Mobile Safari/537.36"
        ]
        
    def init_browser(self, playwright):
        """初始化浏览器并设置反爬措施"""
        browser = playwright.chromium.launch(
            headless=False, 
            args=["--disable-blink-features=AutomationControlled"]
        )
        page = browser.new_page(user_agent=random.choice(self.USER_AGENTS))
        
        # 隐藏自动化痕迹
        page.add_init_script("""
            Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        """)
        
        return browser, page
    
    def crawl_article_list(self, page):
        """爬取文章列表页，获取每篇文章的链接"""
        article_links = []
        current_url = self.journal_url
        page_num = 0
        
        while current_url:
            print(f"正在爬取文章列表页面: 第 {page_num + 1} 页")
            page.goto(current_url)
            time.sleep(random.uniform(3, 6))
            
            try:
                # 等待标题元素出现
                page.wait_for_selector("div.art_title span", timeout=10000)
                page_content = page.content()
            except Exception as e:
                print(f"关键元素未加载，跳过该页: {e}")
                continue
            
            soup = BeautifulSoup(page_content, 'html.parser')
            articles = soup.select("div.articleEntryContainer")
            
            for article in articles:
                try:
                    art_link = article.find('div', class_='art_title').find('a')['href']
                    full_link = urljoin(self.journal_url, art_link)
                    article_links.append(full_link)
                except Exception as e:
                    print(f"解析文章链接时出错: {e}")
            
            page_num += 1
            # 查找下一页链接
            target = soup.select_one('li.pageLink-with-arrow a.nextPage.js__ajaxSearchTrigger')
            if target:
                next_link = f"https://www.tandfonline.com/pb/widgets/ajax/graphql/topContentView/ajaxOpenAccessController?pbContext=%3BsubPage%3Astring%3AOpen+Access+Content%3Bctype%3Astring%3AJournal+Content%3Bjournal%3Ajournal%3Ammis20%3Bwgroup%3Astring%3APublication+Websites%3Bwebsite%3Awebsite%3ATFOPB%3BrequestedJournal%3Ajournal%3Ammis20%3Bpage%3Astring%3ATop+Content+View&widgetId=94efccda-badd-445b-a3dd-54ae401791d6&pageSize=10&subjectTitle=&startPage={page_num}"
                current_url = next_link
            else:
                print("未找到下一页，文章列表爬取结束")
                current_url = None
            
            time.sleep(random.uniform(2, 5))
        
        print(f"共获取到 {len(article_links)} 篇文章的链接")
        return article_links
    
    def extract_article_details(self, page, link):
        """从单篇文章页面提取详细信息"""
        print(f"正在爬取文章详情: {link}")
        page.goto(link, timeout=60000)
        time.sleep(random.uniform(3, 6))
        
        try:
            # 等待内容加载完成
            page.wait_for_selector("div.content", timeout=10000)
            page_content = page.content()
        except Exception as e:
            print(f"文章内容未加载，跳过: {e}")
            return None
        
        soup = BeautifulSoup(page_content, 'html.parser')
        article_data = {}
        
        try:
            # 提取标题
            title = soup.find('span', class_='NLM_article-title hlFld-title').get_text(strip=True)
            article_data['title'] = title
            
            # 提取作者
            authors = soup.find_all('a', class_='author')
            article_data['authors'] = [author.get_text(strip=True) for author in authors]
            
            # 提取页码和时间
            tags = soup.select('div.itemPageRangeHistory span')
            pages = tags[0].get_text(strip=True) if tags else '无页码信息'
            article_data['page'] = pages
            
            # 提取年份（从时间信息中解析）
            time_info = tags[1].get_text(strip=True) if len(tags) > 1 else '无时间信息'
            year = self.extract_year(time_info)
            article_data['year'] = year
            
            # 提取期刊名
            journal = soup.find('span', class_="journal-heading").find('a').get_text(strip=True)
            article_data['journal'] = journal
            
            # 提取卷号和期号
            issue_headings = soup.find_all('span', class_="issue-heading")
            volume = issue_headings[0].get_text(strip=True) if issue_headings else '无卷号信息'
            
            # 解析卷号和期号
            vol_issue = self.parse_volume_issue(volume)
            article_data['volume'] = vol_issue.get('volume', '无卷号信息')
            article_data['issue'] = vol_issue.get('issue', '无期号信息')
            
            # 提取摘要
            abstract = soup.find('p', class_='last').get_text(strip=True)
            article_data['abstract'] = abstract
            
            # 提取关键词
            keywords = soup.find_all('a', class_='kwd-btn keyword-click')
            article_data['keywords'] = [kw.get_text(strip=True) for kw in keywords]
            
            # 保存链接
            article_data['URL'] = link
            
        except Exception as e:
            print(f"解析文章详情时出错: {e}")
            return None
        
        return article_data
    
    def extract_year(self, time_info):
        """从时间信息中提取年份"""
        import re
        year_match = re.search(r'\b(20\d{2})\b', time_info)
        if year_match:
            return year_match.group(1)
        return '未知年份'
    
    def parse_volume_issue(self, volume_text):
        """解析卷号和期号信息"""
        import re
        result = {'volume': '无卷号信息', 'issue': '无期号信息'}
        
        # 匹配卷号模式，如 Volume 15, Issue 2
        volume_match = re.search(r'Volume\s+(\d+)', volume_text)
        if volume_match:
            result['volume'] = volume_match.group(1)
        
        # 匹配期号模式
        issue_match = re.search(r'Issue\s+(\d+)', volume_text)
        if issue_match:
            result['issue'] = issue_match.group(1)
        
        return result
    
    def crawl_all_articles(self):
        """爬取所有文章信息"""
        with sync_playwright() as playwright:
            browser, page = self.init_browser(playwright)
            
            try:
                # 第一步：爬取文章列表链接
                article_links = self.crawl_article_list(page)
                
                # 第二步：爬取每篇文章的详细信息
                for index, link in enumerate(article_links):
                    print(f"正在处理第 {index + 1}/{len(article_links)} 篇文章")
                    article_data = self.extract_article_details(page, link)
                    if article_data:
                        self.articles_data.append(article_data)
                    time.sleep(random.uniform(2, 5))
                
            finally:
                browser.close()
        
        # 保存为JSON文件
        self.save_to_json()
    
    def save_to_json(self):
        """将爬取的数据保存为JSON文件"""
        with open(self.output_file, 'w', encoding='utf-8') as f:
            json.dump(self.articles_data, f, ensure_ascii=False, indent=2)
        
        print(f"爬取完成！共获取到 {len(self.articles_data)} 篇文章的详细信息")
        print(f"数据已保存到: {self.output_file}")

if __name__ == "__main__":
    JOURNAL_URL = "https://www.tandfonline.com/action/showOpenAccess?journalCode=mmis20"
    OUTPUT_FILE = "articles.json"
    
    crawler = TandfonlineCrawler(JOURNAL_URL, OUTPUT_FILE)
    crawler.crawl_all_articles()