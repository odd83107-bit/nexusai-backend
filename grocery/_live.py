import online,time,sys
sys.path.insert(0,'.')
d=online.open_db('sample/online_test.db')
print('victory',online.crawl_victory(d,minutes=0.4,pause=3.0,product_pages=3))
print('tiv',online.crawl_tivtaam(d,minutes=0.2,pause=4.0))
print(d.execute("select chain,count(*),sum(barcode is not null) from online_items group by 1").fetchall(), d.execute("select * from online_chains").fetchall())
