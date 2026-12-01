import json
import pathlib

import joblib
import pandas as pd
import streamlit as st

PAPKA = pathlib.Path(__file__).resolve().parent / 'models'


@st.cache_resource
def zagruzit():
    opisanie = json.loads((PAPKA / 'opisanie.json').read_text(encoding='utf-8'))
    return (joblib.load(PAPKA / 'model_ceny.joblib'),
            joblib.load(PAPKA / 'model_populyarnosti.joblib'),
            opisanie)


model_c, model_p, opisanie = zagruzit()
umolchaniya = opisanie['umolchaniya']
varianty = opisanie['varianty']


def spisok(stolbec):
    znacheniya = list(varianty[stolbec])
    pustoe = 'не указан' if stolbec == 'brand' else 'не указано'
    return [pustoe] + [z for z in znacheniya if z != pustoe]


st.set_page_config(page_title='Прогноз для карточки гири', layout='centered')
st.title('Прогноз цены и популярности гири на Ozon')
st.caption('Прототип сервиса этапа 3. Остальные характеристики карточки берутся типичными для категории.')

with st.form('kartochka'):
    nazvanie = st.text_input('Название товара', 'Гиря чугунная 16 кг')
    kol1, kol2 = st.columns(2)
    ves = kol1.number_input('Вес, кг', min_value=1.0, max_value=48.0, value=16.0, step=1.0)
    brend = kol2.selectbox('Бренд', spisok('brand'))
    vid = kol1.selectbox('Вид гири', spisok('spec__Вид гири'))
    pokrytie = kol2.selectbox('Покрытие', spisok('spec__Покрытие гири'))
    strana = kol1.selectbox('Страна-изготовитель', spisok('spec__Страна-изготовитель'))
    foto = kol2.number_input('Фотографий в карточке', min_value=0, max_value=30, value=8)
    video = kol1.checkbox('Есть видео')
    zapolneno = kol2.slider('Сколько из 7 характеристик заполнено', 0, 7, 5)
    cena_prodavca = st.number_input('Ваша цена без карты, руб (0 — взять прогноз)', min_value=0, value=0, step=100)
    otpravit = st.form_submit_button('Рассчитать')

if otpravit:
    kartochka = {**umolchaniya,
                 'ves_kg': ves, 'brand': brend, 'brend_ukazan': int(brend != 'не указан'),
                 'spec__Вид гири': vid, 'spec__Покрытие гири': pokrytie,
                 'spec__Страна-изготовитель': strana, 'n_photos': foto, 'has_video': int(video),
                 'zapolnennost_kartochki': zapolneno,
                 'title_len': len(nazvanie), 'title_words': len(nazvanie.split())}
    stroka = pd.DataFrame([kartochka])
    cena = 10 ** model_c.predict(stroka[opisanie['priznaki_ceny']])[0]
    stroka['price'] = cena_prodavca if cena_prodavca > 0 else cena / 0.95
    klass = model_p.predict(stroka[opisanie['priznaki_pop']])[0]
    veroyatnosti = pd.Series(model_p.predict_proba(stroka[opisanie['priznaki_pop']])[0],
                             index=model_p.classes_).reindex(opisanie['klassy'])

    k1, k2 = st.columns(2)
    k1.metric('Прогноз цены с Ozon Картой', f'{cena:,.0f} ₽'.replace(',', ' '))
    k2.metric('Класс популярности', klass)
    st.write('Вероятности классов:')
    st.bar_chart(veroyatnosti, color='#4682b4')
    st.caption(f'Модель цены: {opisanie["itog_ceny"]}; модель популярности: {opisanie["itog_pop"]}. '
               'Средняя ошибка прогноза цены на тесте около 42 процентов, поэтому это ориентир, а не точная цена.')
