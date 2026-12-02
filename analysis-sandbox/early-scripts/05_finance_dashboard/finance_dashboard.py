import pandas as pd
import streamlit as st

st.set_page_config(page_title="企業財務分析ダッシュボード",layout="wide")
st.title("企業財務分析＆競合他社ダッシュボード")
@st.cache_data
def get_base_data():
    sample_data={
        "企業名":[
            "テックフロンティア",
            "グローバルロジ",
            "マイルストーンフード",
            "ネクストメディカル",
            "ギガソリューションズ",
        ],
        "売上高(億)":[1200,850,430,2100,620],
        "売上総利益(億)":[500,250,180,700,310],
        "営業利益(億)":[150,40,18,350,90],
        "当期純利益(億)":[100,25,10,220,60],
        "株主資本(億)":[800,300,120,1500,400],
        "株価(円)":[3200,1500,980,5400,2100],
        "PER(倍)":[40,15,25,50,12],
    }
    return pd.DataFrame(sample_data)
df=get_base_data().copy()
st.sidebar.header("内製・保有データの入力")
st.sidebar.write("比較したい企業のデータを入力してください。")
my_company=st.sidebar.text_input("企業名","マイカンパニー")
my_sales=st.sidebar.number_input("売上高(億)",value=750)
my_gross_profit=st.sidebar.number_input("売上総利益(億)",value=300)
my_op_profit=st.sidebar.number_input("営業利益(億)",value=80)
my_net_profit=st.sidebar.number_input("当期純利益(億)",value=50)
my_equity=st.sidebar.number_input("株主資本(億)",value=450)
my_stock_price=st.sidebar.number_input("株価(円)",value=1800)
my_per=st.sidebar.number_input("PER(倍)",value=30)

user_data=pd.DataFrame(
    [
        [
            my_company,
            my_sales,
            my_gross_profit,
            my_op_profit,
            my_net_profit,
            my_equity,
            my_stock_price,
            my_per,
        ]
    ],
    columns=df.columns,
)
df=pd.concat([df,user_data],ignore_index=True)
df["営業利益率(%)"]=((df["営業利益(億)"]/df["売上総利益(億)"])*100).round(2)
df["ROE(%)"]=((df["当期純利益(億)"]/df["株主資本(億)"])*100).round(2)

Q1=df["売上高(億)"].quantile(0.25)
Q3=df["売上高(億)"].quantile(0.75)
IQR=Q3-Q1
low_line=round(Q1-1.5*IQR,2)
up_line=round(Q3+1.5*IQR,2)
bud_companies=df[(df["売上高(億)"]<low_line)|(df["売上高(億)"]>up_line)]

st.subheader("企業データ＆財務指標一覧（入力データ含む）")
st.dataframe(df,use_container_width=True)

st.subheader("売上高に基づく外れ値分析(IQR法)")
col1,col2,col3=st.columns(3)
col1.metric("下限境界値(これ未満は外れ値)",f"{low_line}億円")
col2.metric("上限境界値(これを超えると外れ値)",f"{up_line}億円")
col3.metric("現在の総企業数",f"{len(df)}社")

if not bud_companies.empty:
    st.warning("外れ値として検出された企業があります：")
    st.dataframe(bud_companies[["企業名","売上高(億)","営業利益率(%)","ROE(%)","株価(円)","PER(倍)"]])
else:
    st.success("現在のデータ範囲において、売上高の外れ値企業はありません。")

st.subheader("営業利益率・ROE・PERの比較グラフ")
tab1,tab2,tab3=st.tabs(["営業利益率(%)","ROE(%)","PER(倍)"])
with tab1:
    st.bar_chart(data=df,x="企業名",y="営業利益率(%)")
with tab2:
    st.bar_chart(data=df,x="企業名",y="ROE(%)")
with tab3:
    st.bar_chart(data=df,x="企業名",y="PER(倍)")