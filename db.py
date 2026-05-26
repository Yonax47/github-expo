import mysql.connector

def get_connection():

    return mysql.connector.connect(
        host="mysql-base1sulpaa.alwaysdata.net",
        user="base1sulpaa",
        password="Sulpaa1234@",
        database="base1sulpaa_modelo"
    )