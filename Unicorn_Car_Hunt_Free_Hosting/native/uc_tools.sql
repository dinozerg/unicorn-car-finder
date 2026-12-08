CREATE OR REPLACE FUNCTION {catalog}.{schema}.find_matching_vehicles(
    max_price INT DEFAULT NULL COMMENT 'Maximum asking price in dollars, NULL if unknown',
    preferred_drive STRING DEFAULT NULL COMMENT 'AWD, FWD, RWD, 4WD, or NULL',
    min_seats INT DEFAULT NULL COMMENT 'Minimum seating capacity, or NULL'
)
RETURNS TABLE (id STRING, name STRING, price BIGINT, miles BIGINT, drive STRING, seats BIGINT, cargo STRING, body STRING, transmission STRING, mpg BIGINT)
COMMENT 'Find simulated vehicle listings by explicit buyer requirements. All prices and mileage are fictional. Pass NULL for unknown criteria.'
RETURN SELECT v.id,v.name,v.price,v.miles,v.drive,v.seats,v.cargo,v.body,v.transmission,v.mpg
FROM {catalog}.{schema}.vehicles v
WHERE (max_price IS NULL OR v.price <= max_price)
AND (preferred_drive IS NULL OR upper(v.drive)=upper(preferred_drive))
AND (min_seats IS NULL OR v.seats>=min_seats)
ORDER BY v.price;
-- SPLIT
CREATE OR REPLACE FUNCTION {catalog}.{schema}.get_vehicle(vehicle_id STRING COMMENT 'Simulated listing ID such as OUTBACK')
RETURNS TABLE (id STRING, name STRING, price BIGINT, miles BIGINT, drive STRING, seats BIGINT, cargo STRING, body STRING, transmission STRING, mpg BIGINT)
COMMENT 'Retrieve one simulated vehicle listing by its ID, including asking price and specifications.'
RETURN SELECT v.id,v.name,v.price,v.miles,v.drive,v.seats,v.cargo,v.body,v.transmission,v.mpg
FROM {catalog}.{schema}.vehicles v WHERE upper(v.id)=upper(vehicle_id);
