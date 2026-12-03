# Aturan DSL untuk Order Management System (Latihan No.3)
# Kelas.metode dipakai agar metode bernama sama (mis. __init__) tidak tertukar.

# Blok C: calculate_tax dan pemanggilnya
CHECK FUNCTION Order.calculate_tax
    PARAM tax_rate TYPE float
    VARIABLE tax TYPE float
    RETURN TYPE float
    REQUIRE NUMERIC OPERANDS
END
CHECK CALL Order.calculate_tax
    ARG 1 TYPE float
END

# Pembanding yang benar
CHECK FUNCTION Order.apply_discount
    PARAM percentage TYPE float
    VARIABLE discount TYPE float
    RETURN TYPE float
    REQUIRE NUMERIC OPERANDS
END
CHECK CALL Order.apply_discount
    ARG 1 TYPE float
END

CHECK FUNCTION OrderService.process_order
    PARAM discount TYPE float
    VARIABLE final_price TYPE float
    VARIABLE tax TYPE float
    RETURN TYPE float
    REQUIRE NUMERIC OPERANDS
END
CHECK CALL OrderService.process_order
    ARG 2 TYPE float
END

# Blok D: calculate_bulk_price
CHECK FUNCTION calculate_bulk_price
    PARAM discount TYPE float
    VARIABLE total TYPE float
    RETURN TYPE float
    REQUIRE NUMERIC OPERANDS
END

# Blok tambahan: Product, add_item, find_order
CHECK FUNCTION Product.__init__
    PARAM product_id TYPE int
    PARAM price TYPE float
END
CHECK CALL Product
    ARG 1 TYPE int
    ARG 3 TYPE float
END

CHECK FUNCTION Order.add_item
    PARAM quantity TYPE int
    REQUIRE NUMERIC OPERANDS
END
CHECK CALL Order.add_item
    ARG 2 TYPE int
END

CHECK FUNCTION OrderService.find_order
    PARAM order_id TYPE int
END
